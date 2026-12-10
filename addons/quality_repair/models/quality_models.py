# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, models
from odoo import fields as of
from odoo.exceptions import ValidationError

_REPAIR_MODEL = "repair.order"
_POINT_MODEL = "quality.point"
_CHECK_MODEL = "quality.check"
_ALERT_MODEL = "quality.alert"


class RepairQualityPoint(models.Model):
    _inherit = _POINT_MODEL

    @api.constrains("measure_on", "picking_type_ids")
    def _check_picking_type_code(self) -> None:
        for point in self:
            has_repair_op = any(pt.code == "repair_operation" for pt in point.picking_type_ids)
            if point.measure_on == "move_line" and has_repair_op:
                raise ValidationError(
                    _(
                        "Quantity-level inspection granularity cannot be assigned to "
                        "Repair operation types."
                    )
                )


class RepairQualityCheck(models.Model):
    _inherit = _CHECK_MODEL
    _check_company_auto = True

    repair_id = of.Many2one(
        _REPAIR_MODEL,
        string="Repair Order",
        check_company=True,
        index="btree_not_null",
        ondelete="cascade",
    )

    def _should_hide_repair_id(self) -> bool:
        self.ensure_one()
        return bool(self.picking_id or getattr(self, "production_id", False))

    def _should_hide_production_id(self) -> bool:
        self.ensure_one()
        return bool(self.repair_id) or super()._should_hide_production_id()

    def _should_hide_picking_id(self) -> bool:
        self.ensure_one()
        return bool(self.repair_id) or super()._should_hide_picking_id()

    @api.depends("repair_id", "repair_id.product_id")
    def _compute_allowed_product_ids(self) -> None:
        super()._compute_allowed_product_ids()
        for chk in self.filtered("repair_id"):
            chk.allowed_product_ids = chk.repair_id.product_id

    @api.constrains("product_id", "repair_id")
    def _check_allowed_product_ids_with_repair(self) -> None:
        for chk in self:
            if chk.repair_id and chk.product_id and chk.repair_id.product_id:
                if chk.product_id != chk.repair_id.product_id:
                    raise ValidationError(
                        _(
                            "Product '%(prod)s' does not match the item repaired by '%(order)s'.",
                            prod=chk.product_id.display_name,
                            order=chk.repair_id.display_name,
                        )
                    )

    def _can_move_to_failure_location(self) -> bool:
        self.ensure_one()
        return bool(self.repair_id) or super()._can_move_to_failure_location()

    def _assign_repair_dest(self, dest_id: int) -> None:
        self.repair_id.write({"product_location_dest_id": dest_id})

    def _move_to_failure_location_operation(self, failure_location_id: int) -> bool:
        self.ensure_one()
        if not self.repair_id:
            return super()._move_to_failure_location_operation(failure_location_id)
        self._assign_repair_dest(failure_location_id)
        return True

    def _move_to_failure_location_product(
        self, failure_location_id: int, qty_failed: float = 0.0
    ) -> bool:
        self.ensure_one()
        if not self.repair_id:
            return super()._move_to_failure_location_product(
                failure_location_id, qty_failed=qty_failed
            )
        self._assign_repair_dest(failure_location_id)
        return True

    def do_alert(self) -> dict:
        action = super().do_alert()
        if self.repair_id and action.get("res_id"):
            self.env[_ALERT_MODEL].browse(action["res_id"]).write({"repair_id": self.repair_id.id})
        return action


class RepairQualityAlert(models.Model):
    _inherit = _ALERT_MODEL
    _check_company_auto = True

    repair_id = of.Many2one(
        _REPAIR_MODEL,
        string="Repair Order",
        check_company=True,
        index="btree_not_null",
    )
