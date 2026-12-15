# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models
from odoo.exceptions import UserError

SLOT_RELATION = "planning_field_service_slot_lot_rel"
EQUIPMENT_GROUP = "planning.group_field_service_allow_equipment"


class FieldServiceStockLot(models.Model):
    _inherit = "stock.lot"

    slot_ids = fields.Many2many(
        "planning.slot",
        relation=SLOT_RELATION,
        column1="lot_id",
        column2="slot_id",
        string="Shifts",
        copy=False,
    )
    slots_count = fields.Integer(string="Interventions", compute="_compute_slots_count")
    is_equipment_enabled = fields.Boolean(
        string="Equipment Enabled", compute="_compute_equipment_visibility"
    )
    is_delivery_date_visible = fields.Boolean(
        string="Delivery Date Visible", compute="_compute_equipment_visibility"
    )
    delivery_date = fields.Datetime(
        string="Delivery Date",
        compute="_compute_delivery_date",
        inverse="_inverse_delivery_date",
    )

    @api.depends("slot_ids")
    def _compute_slots_count(self):  # count linked shifts
        for lot in self:
            lot.slots_count = len(lot.slot_ids)  # one per shift

    def _compute_equipment_visibility(self):
        enabled = self.env["res.groups"]._is_feature_enabled(EQUIPMENT_GROUP)
        for lot in self:
            owners = lot._get_customer_owners()
            lot.is_equipment_enabled = enabled
            lot.is_delivery_date_visible = enabled and len(owners) == 1

    def _get_customer_owners(self):
        self.ensure_one()
        owners = self.env["res.partner"]
        for partner in self.partner_ids:
            commercial = partner.commercial_partner_id or partner
            if commercial not in owners:
                owners |= commercial
        return owners

    def _get_customer_quantities_by_lot(self):  # aggregate lot amounts
        self.ensure_one()
        result = {}
        for line in self._get_customer_move_lines():
            result[line.lot_id.id] = result.get(line.lot_id.id, 0.0) + line.quantity
        return result

    def _get_customer_move_lines(self):
        self.ensure_one()
        lines = (
            self.env["stock.move.line"]
            .sudo()
            .search(
                [
                    ("lot_id", "in", self.ids),
                    ("state", "=", "done"),
                ]
            )
        )
        return lines.filtered(
            lambda line: line.location_dest_usage == "customer" or line.location_usage == "customer"
        )

    def _get_last_delivery(self):
        self.ensure_one()
        net_qty = 0.0
        last_line = False
        lines = self._get_customer_move_lines().sorted(
            key=lambda line: line.date
            or (line.picking_id or line.move_id.picking_id).date_done
            or fields.Datetime.now()
        )
        for line in lines:
            if line.location_dest_usage == "customer":
                net_qty += line.quantity
                last_line = line
            elif line.location_usage == "customer":
                net_qty -= line.quantity
        if net_qty <= 0 or not last_line:
            return {"line": False, "picking": False, "date": False, "quantity": net_qty}
        picking = last_line.picking_id or last_line.move_id.picking_id
        date_done = (
            (picking.date_done or last_line.date or last_line.create_date)
            if picking
            else last_line.date
        )
        return {"line": last_line, "picking": picking, "date": date_done, "quantity": net_qty}

    @api.depends("partner_ids")
    def _compute_delivery_date(self):
        for lot in self:
            lot.delivery_date = lot._get_last_delivery()["date"] or False

    def _inverse_delivery_date(self):
        for lot in self:
            info = lot._get_last_delivery()
            picking = info.get("picking")
            new_date = (
                fields.Datetime.to_datetime(lot.delivery_date) if lot.delivery_date else False
            )
            if not picking:
                if new_date:
                    raise UserError(
                        _(
                            "Serial/Lot number %s has not been delivered to a customer yet, "
                            "so a delivery date cannot be set on it.",
                            lot.name,
                        )
                    )
                continue
            if not new_date:
                raise UserError(
                    _(
                        "The delivery date of %(lot)s is tied to delivery transfer %(picking)s "
                        "and cannot be cleared while the item is still with the customer.",
                        lot=lot.name,
                        picking=picking.name,
                    )
                )
            picking.sudo().write({"date_done": new_date})

    def action_view_slots(self):
        self.ensure_one()
        action = {
            "type": "ir.actions.act_window",
            "name": _("Interventions"),
            "res_model": "planning.slot",
            "view_mode": "list,kanban,form",
            "domain": [("lot_ids", "in", self.ids)],
        }
        if self.slots_count == 1:
            action.update({"view_mode": "form", "res_id": self.slot_ids.id})
        return action
