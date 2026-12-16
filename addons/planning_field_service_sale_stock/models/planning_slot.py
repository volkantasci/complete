# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models
from odoo.exceptions import UserError


class FieldServiceStockSlot(models.Model):
    _inherit = "planning.slot"

    deliveries_total = fields.Integer(
        string="Deliveries", compute="_compute_deliveries", compute_sudo=True
    )
    deliveries_done = fields.Integer(
        string="Deliveries Done", compute="_compute_deliveries", compute_sudo=True
    )

    def _get_fsm_pickings(self):
        self.ensure_one()
        order = self.sale_order_id if "sale_order_id" in self._fields else False
        if not order:
            return self.env["stock.picking"]
        lines = order.order_line.filtered(lambda line: line.planning_slot_id == self)
        if not lines:
            lines = order.order_line.filtered(lambda line: line.product_id.type != "service")
        moves = lines.mapped("move_ids")
        movings = moves.filtered(lambda m: m.state != "cancel").picking_id
        pickings = order.picking_ids.filtered(lambda p: p.state != "cancel")
        return (movings | pickings).exists()

    @api.depends(
        "sale_order_id", "sale_order_id.picking_ids.state", "sale_order_id.order_line.move_ids"
    )
    def _compute_deliveries(self):
        for slot in self:
            pickings = slot._get_fsm_pickings()
            slot.deliveries_total = len(pickings)
            slot.deliveries_done = len(pickings.filtered(lambda p: p.state == "done"))

    def action_fsm_pick_up(self):
        self.ensure_one()
        pickings = self._get_fsm_pickings()
        action = {
            "type": "ir.actions.act_window",
            "name": _("Deliveries"),
            "res_model": "stock.picking",
            "view_mode": "list,form",
            "domain": [("id", "in", pickings.ids)],
        }
        if len(pickings) == 1:
            action.update({"view_mode": "form", "res_id": pickings.id})
        return action

    def _open_stock_tracking_wizard(self, product, from_onchange=False):
        self.ensure_one()
        order = (
            self._ensure_fsm_sale_order()
            if hasattr(self, "_ensure_fsm_sale_order")
            else self.env["sale.order"]
        )
        if not order:
            raise UserError(_("Add the product to the intervention before assigning serials."))
        line = self.env["sale.order.line"]
        if hasattr(self, "_get_fsm_material_lines"):
            line = self._get_fsm_material_lines([product.id]).filtered(
                lambda line: line.product_id == product
            )[:1]
        if not line:
            line = self.env["sale.order.line"].create(
                {
                    "order_id": order.id,
                    "product_id": product.id,
                    "product_uom_qty": 1.0,
                    "planning_slot_id": self.id,
                }
            )
        wizard = self.env["field.service.stock.tracking"].create(
            {
                "planning_slot_id": self.id,
                "product_id": product.id,
                "company_id": self.company_id.id,
                "tracking_line_ids": [
                    (
                        0,
                        0,
                        {
                            "quantity": 1.0,
                            "sale_order_line_id": line.id,
                            "warehouse_id": self._get_target_warehouse_id().id or False,
                        },
                    )
                ],
            }
        )
        view = self.env.ref(
            "planning_field_service_sale_stock.field_service_stock_tracking_view_form"
        )
        return {
            "type": "ir.actions.act_window",
            "name": _("Validate Lot/Serial Number"),
            "res_model": "field.service.stock.tracking",
            "res_id": wizard.id,
            "view_mode": "form",
            "target": "new",
            "views": [(view.id, "form")],
        }

    def _get_target_warehouse_id(self):
        self.ensure_one()
        users = self.resource_ids.mapped("user_id")
        if users:
            wh = users[:1].with_company(self.company_id)._get_default_warehouse_id()
            if wh:
                return wh
        if (
            "sale_order_id" in self._fields
            and self.sale_order_id
            and self.sale_order_id.warehouse_id
        ):
            return self.sale_order_id.warehouse_id
        return self.env["stock.warehouse"].search(
            [("company_id", "=", self.company_id.id)], limit=1
        )

    def _validate_stock(self):
        self.ensure_one()
        pickings = self._get_fsm_pickings()
        for picking in pickings:
            if picking.state == "done":
                continue
            if picking.state == "draft":
                picking.action_confirm()
            if picking.state == "confirmed":
                picking.action_assign()
            for move in picking.move_ids.filtered(lambda m: m.state not in ("done", "cancel")):
                if move.sale_line_id and move.sale_line_id.fsm_lot_id and not move.lot_ids:
                    move.lot_ids = [(6, 0, move.sale_line_id.fsm_lot_id.ids)]
                if not move.picked:
                    move.picked = True
                if move.quantity != move.product_uom_qty:
                    if not move.move_line_ids or not move.product_id.tracking:
                        move.quantity = move.product_uom_qty
                    else:
                        for ml in move.move_line_ids:
                            ml.quantity = (
                                move.product_uom_qty
                                if len(move.move_line_ids) == 1
                                else ml.quantity
                            )
                        if len(move.move_line_ids) == 1:
                            move.picked = True
            if picking.state in ("assigned", "confirmed", "waiting"):
                res = picking.with_context(skip_sanity_check=False).button_validate()
                if isinstance(res, dict) and res.get("res_model"):
                    return res
        self._update_equipment_from_materials()
        return True

    def _update_equipment_from_materials(self):
        self.ensure_one()
        if "lot_ids" not in self._fields:
            return True
        order = self.sale_order_id if "sale_order_id" in self._fields else False
        delivered_lots = self.env["stock.lot"]
        if order:
            lines = order.order_line.filtered(lambda line: line.planning_slot_id == self)
            for line in lines:
                product = line.product_id
                if product.tracking not in ("serial", "lot"):
                    continue
                done_moves = line.move_ids.filtered(
                    lambda m: m.state == "done" and m.location_dest_id.usage == "customer"
                )
                movement_lots = done_moves.mapped("move_line_ids.lot_id")
                if line.fsm_lot_id:
                    movement_lots |= line.fsm_lot_id
                for lot in movement_lots:
                    if self.partner_id:
                        lot.sudo().write(
                            {"partner_ids": [(4, self.partner_id.commercial_partner_id.id)]}
                        )
                    delivered_lots |= lot
        if delivered_lots:
            self.sudo().with_context(fsm_stock_skip_inverse=True).write(
                {"lot_ids": [(4, lot.id) for lot in delivered_lots]}
            )
        return True

    def _prepare_materials_delivery(self, timesheets):  # delivery prep
        res = super()._prepare_materials_delivery(timesheets)
        self.ensure_one()
        if res:
            self._validate_stock()
        return res

    def action_view_material(self):
        action = super().action_view_material()
        wh = self._get_target_warehouse_id()
        if wh and isinstance(action.get("context"), dict):
            action["context"]["warehouse_id"] = wh.id
        return action
