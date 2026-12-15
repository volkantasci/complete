# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models
from odoo.exceptions import UserError


class FieldServiceStockTracking(models.TransientModel):  # lot wizard
    _name = "field.service.stock.tracking"
    _description = "Track Stock"

    planning_slot_id = fields.Many2one("planning.slot", string="Intervention", required=True)
    product_id = fields.Many2one("product.product", string="Product", required=True)
    tracking = fields.Selection(related="product_id.tracking", string="Tracking")
    tracking_line_ids = fields.One2many(
        "field.service.stock.tracking.line",
        "wizard_id",
        string="Lines",
    )
    tracking_validated_line_ids = fields.One2many(
        "field.service.stock.tracking.line",
        "wizard_id",
        string="Validated Lines",
        domain=[("validated", "=", True)],
    )
    company_id = fields.Many2one(
        "res.company", string="Company", default=lambda self: self.env.company
    )
    is_same_warehouse = fields.Boolean(
        string="Same Warehouse", compute="_compute_is_same_warehouse"
    )

    @api.depends("planning_slot_id", "company_id")
    def _compute_is_same_warehouse(self):  # same warehouse flag
        for wizard in self:
            warehouse = wizard._get_target_warehouse()
            wizard.is_same_warehouse = bool(
                warehouse
                and wizard.planning_slot_id.sale_order_id
                and wizard.planning_slot_id.sale_order_id.warehouse_id == warehouse
            )

    def _get_target_warehouse(self):
        self.ensure_one()
        slot = self.planning_slot_id
        order = slot.sale_order_id if "sale_order_id" in slot._fields else False
        if order and order.warehouse_id:
            return order.warehouse_id
        users = slot.resource_ids.mapped("user_id")
        if users:
            wh = users[:1].with_company(self.company_id)._get_default_warehouse_id()
            if wh:
                return wh
        return self.env["stock.warehouse"].search(
            [("company_id", "=", self.company_id.id)], limit=1
        )

    def generate_lot(self):
        self.ensure_one()
        slot = self.planning_slot_id
        order = slot.sale_order_id if "sale_order_id" in slot._fields else False
        if not order:
            raise UserError(_("Add the product to the intervention before tracking its lots."))
        lines = order.order_line.filtered(
            lambda line: line.product_id == self.product_id and line.planning_slot_id == slot
        )
        if not lines:
            lines = order.order_line.filtered(lambda line: line.product_id == self.product_id)[:1]
        line = lines[:1]
        lots = self.tracking_line_ids.mapped("lot_id")
        for entry in self.tracking_line_ids:
            entry.validated = bool(entry.lot_id)
        if line:
            line.fsm_lot_id = lots[:1] if len(lots) == 1 else False
            if self.product_id.tracking == "serial" and lots:
                line.write({"product_uom_qty": max(len(lots), 1)})
            elif lots:
                total = sum(self.tracking_line_ids.mapped("quantity"))
                line.write({"product_uom_qty": total})
            moves = line.move_ids.filtered(lambda m: m.state not in ("done", "cancel"))
            for move in moves:
                if lots:
                    move.lot_ids = [(6, 0, lots.ids)]
        if hasattr(slot, "_update_equipment_from_materials"):
            slot._update_equipment_from_materials()
        return {"type": "ir.actions.act_window_close"}


class FieldServiceStockTrackingLine(models.TransientModel):  # wizard line
    _name = "field.service.stock.tracking.line"
    _description = "Track Stock Line"

    wizard_id = fields.Many2one("field.service.stock.tracking", ondelete="cascade", required=True)
    lot_id = fields.Many2one("stock.lot", string="Lot/Serial Number", check_company=True)
    quantity = fields.Float(string="Quantity", default=1.0, required=True)
    product_id = fields.Many2one(
        "product.product", related="wizard_id.product_id", store=False, readonly=True
    )
    sale_order_line_id = fields.Many2one("sale.order.line", string="Sales Order Item")
    company_id = fields.Many2one(
        "res.company", related="wizard_id.company_id", store=False, readonly=True
    )
    warehouse_id = fields.Many2one("stock.warehouse", string="Warehouse")
    is_same_warehouse = fields.Boolean(related="wizard_id.is_same_warehouse")
    validated = fields.Boolean(default=False)

    @api.onchange("wizard_id")
    def _onchange_wizard(self):
        if self.wizard_id and not self.warehouse_id:
            self.warehouse_id = self.wizard_id._get_target_warehouse()
