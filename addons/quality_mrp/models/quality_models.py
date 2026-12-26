# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from typing import Any

from odoo import _, api, models
from odoo import fields as of
from odoo.exceptions import ValidationError

_MODEL_MO = "mrp.production"
_MODEL_POINT = "quality.point"
_MODEL_CHECK = "quality.check"
_MODEL_ALERT = "quality.alert"


class QualityMrpPoint(models.Model):
    _inherit = _MODEL_POINT

    def _get_domain_for_production(self, quality_points_domain: list[Any]) -> list[Any]:
        """Hook allowing downstream routing bridges to refine MO control-point lookup."""
        return list(quality_points_domain)

    @api.constrains("measure_on", "picking_type_ids")
    def _check_measure_on(self) -> None:
        for point in self:
            if point.measure_on != "move_line":
                continue
            has_mrp_op = any(op_type.code == "mrp_operation" for op_type in point.picking_type_ids)
            if has_mrp_op:
                raise ValidationError(
                    _(
                        "Quantity-level inspection ('move_line') is unsupported on "
                        "Manufacturing operation types. Choose Operation or Product instead."
                    )
                )


class QualityMrpCheck(models.Model):
    _inherit = _MODEL_CHECK

    production_id = of.Many2one(
        _MODEL_MO,
        string="Production Order",
        check_company=True,
        ondelete="cascade",
        index=True,
    )

    def _should_hide_production_id(self) -> bool:
        self.ensure_one()
        return bool(self.picking_id or getattr(self, "repair_id", False))

    def _should_hide_picking_id(self) -> bool:
        self.ensure_one()
        if self.production_id:
            return True
        return super()._should_hide_picking_id()

    def _should_hide_repair_id(self) -> bool:
        self.ensure_one()
        if self.production_id:
            return True
        return super()._should_hide_repair_id()

    def _production_finished_products(self) -> Any:
        self.ensure_one()
        active_moves = self.production_id.move_finished_ids.filtered(lambda m: m.state != "cancel")
        if active_moves:
            return active_moves.mapped("product_id")
        return self.production_id.product_id

    def _production_checked_products(self) -> Any:
        """Products the order's quality checks may inspect: outputs and components."""
        self.ensure_one()
        order = self.production_id
        components = order.move_raw_ids.filtered(lambda m: m.state != "cancel")
        return (self._production_finished_products() | components.mapped("product_id")).filtered(
            bool
        )

    @api.depends(
        "production_id",
        "production_id.move_finished_ids.product_id",
        "production_id.move_raw_ids.product_id",
        "production_id.product_id",
    )
    def _compute_allowed_product_ids(self) -> None:
        super()._compute_allowed_product_ids()
        for chk in self:
            if chk.production_id:
                chk.allowed_product_ids = chk._production_checked_products()

    @api.constrains("product_id", "production_id", "measure_on")
    def _check_allowed_product_ids_with_production(self) -> None:
        for chk in self:
            if not chk.production_id or not chk.product_id:
                continue
            if chk.measure_on == "operation" or getattr(chk, "workorder_id", False):
                continue
            permitted = chk._production_checked_products()
            if permitted and chk.product_id not in permitted:
                raise ValidationError(
                    _(
                        "Product %(prod)s is not an output of manufacturing order %(mo)s.",
                        prod=chk.product_id.display_name,
                        mo=chk.production_id.display_name,
                    )
                )

    @api.depends("production_id.qty_producing")
    def _compute_qty_line(self) -> None:
        base_compute = super()._compute_qty_line
        base_compute()
        for row in self:
            mo = row.production_id
            if mo and not row.move_line_id:
                row.qty_line = mo.qty_producing

    def _can_move_to_failure_location(self) -> bool:
        self.ensure_one()
        mo = self.production_id
        if mo and mo.move_finished_ids.filtered(lambda m: m.state != "cancel"):
            return True
        return super()._can_move_to_failure_location()

    @staticmethod
    def _redirect_moves_destination(moves: Any, dest_location_id: int) -> bool:
        open_moves = moves.filtered(lambda m: m.state not in ("done", "cancel"))
        if not open_moves:
            return False
        open_moves.write({"location_dest_id": dest_location_id})
        open_lines = open_moves.mapped("move_line_ids").filtered(
            lambda ml: ml.state not in ("done", "cancel")
        )
        if open_lines:
            open_lines.write({"location_dest_id": dest_location_id})
        return True

    def _move_to_failure_location_operation(self, failure_location_id: int) -> bool:
        self.ensure_one()
        mo = self.production_id
        if not mo:
            parent_op = super()._move_to_failure_location_operation
            return parent_op(failure_location_id)
        return self._redirect_moves_destination(mo.move_finished_ids, failure_location_id)

    def _move_to_failure_location_product(
        self, failure_location_id: int, qty_failed: float = 0.0
    ) -> bool:
        self.ensure_one()
        mo = self.production_id
        if not mo:
            parent_prod = super()._move_to_failure_location_product
            return parent_prod(failure_location_id, qty_failed=qty_failed)
        targets = self.move_id or mo.move_finished_ids.filtered(
            lambda m: m.product_id == self.product_id
        )
        return self._redirect_moves_destination(targets, failure_location_id)

    def do_fail(self) -> Any:
        result = super().do_fail()
        for chk in self:
            if not chk.production_id or getattr(chk, "workorder_id", False):
                continue
            if chk.product_id.tracking != "serial":
                continue
            if chk.move_line_id:
                chk.move_line_id.picked = False
            finished = chk.move_id or chk.production_id.move_finished_ids.filtered(
                lambda m, p=chk.product_id: m.state != "cancel" and m.product_id == p
            )
            if finished:
                finished.mapped("move_line_ids").filtered(
                    lambda ml: ml.state not in ("done", "cancel")
                ).write({"picked": False})
                finished.filtered(lambda m: m.state not in ("done", "cancel")).write(
                    {"picked": False}
                )
        return result

    def do_alert(self) -> dict[str, Any]:
        action = super().do_alert()
        alert_id = action.get("res_id") if isinstance(action, dict) else False
        if alert_id and self.production_id:
            self.env[_MODEL_ALERT].browse(alert_id).write({"production_id": self.production_id.id})
        return action


class QualityMrpAlert(models.Model):
    _inherit = _MODEL_ALERT

    production_id = of.Many2one(
        _MODEL_MO,
        string="Production Order",
        check_company=True,
        index=True,
    )
