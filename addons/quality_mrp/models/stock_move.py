# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from typing import Any

from odoo import models

_MODEL_MOVE = "stock.move"
_MODEL_LINE = "stock.move.line"
_MODEL_POINT = "quality.point"
_MODEL_CHECK = "quality.check"


class QualityMrpStockMove(models.Model):
    _inherit = _MODEL_MOVE

    def _action_confirm(
        self, merge: bool = True, merge_into: Any = False, create_proc: bool = True
    ) -> Any:
        confirmed = super()._action_confirm(
            merge=merge, merge_into=merge_into, create_proc=create_proc
        )
        confirmed._create_quality_checks_for_mo()
        return confirmed

    def _create_quality_checks_for_mo(self) -> bool:
        grouped: dict[Any, Any] = {}
        empty_moves = self.env[_MODEL_MOVE]
        for mv in self:
            # Finished moves carry production_id, component moves
            # raw_material_production_id; both group under the same order.
            order = mv.production_id or mv.raw_material_production_id
            if (
                order
                and order.picking_type_id
                and mv.product_id
                and mv.state != "cancel"
                and not mv._is_scrap_quality_move()
            ):
                grouped[order] = grouped.get(order, empty_moves) | mv

        if not grouped:
            return True

        point_env = self.env[_MODEL_POINT]
        payloads: list[dict[str, Any]] = []
        for order, finished_moves in grouped.items():
            products = finished_moves.mapped("product_id")
            base_dom = point_env._get_domain(products.ids, order.picking_type_id.id)
            scoped_dom = point_env._get_domain_for_production(base_dom)
            points = point_env.sudo().search(scoped_dom)
            if not points:
                continue
            existing = order.check_ids.filtered(lambda c: not getattr(c, "workorder_id", False))
            for pt in points:
                if not pt.check_execute_now():
                    continue
                if pt.measure_on == "operation":
                    if existing.filtered(lambda c, p=pt: c.point_id == p):
                        continue
                    vals = pt._prepare_single_check_vals(order.company_id.id)
                    vals["production_id"] = order.id
                    payloads.append(vals)
                elif pt.measure_on == "product":
                    for mv in finished_moves:
                        if not pt._matches_product(mv.product_id):
                            continue
                        if existing.filtered(
                            lambda c, p=pt, pr=mv.product_id: c.point_id == p and c.product_id == pr
                        ):
                            continue
                        vals = pt._prepare_single_check_vals(
                            order.company_id.id, product=mv.product_id
                        )
                        vals.update({"production_id": order.id, "move_id": mv.id})
                        payloads.append(vals)
                else:
                    for mv in finished_moves:
                        if not pt._matches_product(mv.product_id):
                            continue
                        lines = mv.move_line_ids
                        if lines:
                            for line in lines:
                                if existing.filtered(
                                    lambda c, p=pt, ml=line: (
                                        c.point_id == p and c.move_line_id == ml
                                    )
                                ):
                                    continue
                                vals = line._get_check_values(pt)
                                payloads.append(vals)
                        elif not existing.filtered(
                            lambda c, p=pt, m=mv: c.point_id == p and c.move_id == m
                        ):
                            vals = pt._prepare_single_check_vals(
                                order.company_id.id, product=mv.product_id
                            )
                            vals.update({"production_id": order.id, "move_id": mv.id})
                            payloads.append(vals)
        if payloads:
            self.env[_MODEL_CHECK].sudo().create(payloads)
        return True


class QualityMrpStockMoveLine(models.Model):
    _inherit = _MODEL_LINE

    def _get_check_values(self, quality_point: Any) -> dict[str, Any]:
        self.ensure_one()
        parent = getattr(super(), "_get_check_values", None)
        vals = (
            parent(quality_point)
            if parent
            else quality_point._prepare_single_check_vals(
                self.company_id.id, product=self.product_id
            )
        )
        vals.setdefault("move_id", self.move_id.id)
        vals.setdefault("move_line_id", self.id)
        if self.lot_id:
            vals.setdefault("lot_ids", [(6, 0, [self.lot_id.id])])
        if self.move_id.production_id:
            vals["production_id"] = self.move_id.production_id.id
        return vals

    def _get_quality_points_all_products(self, quality_points_by_picking_type: Any) -> Any:
        parent = getattr(super(), "_get_quality_points_all_products", None)
        if parent:
            return parent(quality_points_by_picking_type)
        return self.env[_MODEL_POINT]

    def _create_quality_check_at_write(self, vals: dict[str, Any]) -> bool:
        parent = getattr(super(), "_create_quality_check_at_write", None)
        if parent and parent(vals):
            return True
        return bool(
            any(line.move_id.production_id for line in self)
            and any(key in vals for key in ("lot_id", "lot_name", "quantity", "qty_done"))
        )

    def _filter_move_lines_applicable_for_quality_check(self) -> Any:
        parent = getattr(super(), "_filter_move_lines_applicable_for_quality_check", None)
        base_lines = parent() if parent else self
        mo_finished = self.filtered(lambda ml: bool(ml.move_id.production_id))
        return base_lines | mo_finished
