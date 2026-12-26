# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class StockMove(models.Model):
    _inherit = "stock.move"

    def _action_confirm(self, merge=True, merge_into=False, create_proc=True):
        moves = super()._action_confirm(merge=merge, merge_into=merge_into, create_proc=create_proc)
        moves._create_quality_checks()
        return moves

    def _is_scrap_quality_move(self):
        """Whether this move is a scrap: its scrap flag or an inventory-location end."""
        self.ensure_one()
        if getattr(self, "is_scrap", False):
            return True
        return any(
            location.usage == "inventory"
            for location in (self.location_id, self.location_dest_id)
        )

    def _create_quality_checks(self):
        point_model = self.env["quality.point"]
        check_model = self.env["quality.check"]
        by_picking = {}
        for mv in self:
            # Scrap moves never collect checks; group the rest by their own transfer.
            if (
                mv.picking_id
                and mv.picking_type_id
                and mv.product_id
                and not mv._is_scrap_quality_move()
            ):
                by_picking.setdefault(mv.picking_id, self.env["stock.move"])
                by_picking[mv.picking_id] |= mv

        to_create = []
        for picking, moves in by_picking.items():
            products = moves.mapped("product_id")
            dom = point_model._get_domain(products.ids, picking.picking_type_id.id)
            points = point_model.sudo().search(dom)
            if not points:
                continue
            existing = picking.quality_check_ids
            for pt in points:
                if not pt.check_execute_now():
                    continue
                if pt.measure_on == "operation":
                    if existing.filtered(lambda c, p=pt: c.point_id == p):
                        continue
                    vals = pt._prepare_single_check_vals(picking.company_id.id)
                    vals.update(
                        {
                            "picking_id": picking.id,
                            "partner_id": picking.partner_id.id,
                        }
                    )
                    to_create.append(vals)
                elif pt.measure_on == "product":
                    for mv in moves:
                        if not pt._matches_product(mv.product_id):
                            continue
                        if existing.filtered(
                            lambda c, p=pt, pr=mv.product_id: c.point_id == p and c.product_id == pr
                        ):
                            continue
                        vals = pt._prepare_single_check_vals(
                            picking.company_id.id, product=mv.product_id
                        )
                        vals.update(
                            {
                                "picking_id": picking.id,
                                "move_id": mv.id,
                                "partner_id": picking.partner_id.id,
                            }
                        )
                        to_create.append(vals)
                else:
                    for mv in moves:
                        if not pt._matches_product(mv.product_id):
                            continue
                        lines = mv.move_line_ids
                        if lines:
                            for ml in lines:
                                if existing.filtered(
                                    lambda c, p=pt, line=ml: (
                                        c.point_id == p and c.move_line_id == line
                                    )
                                ):
                                    continue
                                vals = pt._prepare_single_check_vals(
                                    picking.company_id.id, product=mv.product_id
                                )
                                vals.update(
                                    {
                                        "picking_id": picking.id,
                                        "move_id": mv.id,
                                        "move_line_id": ml.id,
                                        "partner_id": picking.partner_id.id,
                                    }
                                )
                                if ml.lot_id:
                                    vals["lot_ids"] = [(6, 0, [ml.lot_id.id])]
                                to_create.append(vals)
                        elif not existing.filtered(
                            lambda c, p=pt, m=mv: c.point_id == p and c.move_id == m
                        ):
                            vals = pt._prepare_single_check_vals(
                                picking.company_id.id, product=mv.product_id
                            )
                            vals.update(
                                {
                                    "picking_id": picking.id,
                                    "move_id": mv.id,
                                    "partner_id": picking.partner_id.id,
                                }
                            )
                            to_create.append(vals)
        if to_create:
            check_model.sudo().create(to_create)
        return True
