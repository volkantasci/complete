# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import api, fields, models


class HelpdeskTicket(models.Model):  # clean-room bridge
    _inherit = "helpdesk.ticket"

    repair_ids = fields.One2many(
        "repair.order",
        "ticket_id",
        string="Repair Orders",
        copy=False,
    )
    repairs_count = fields.Integer(
        string="Repairs Count",
        compute="_compute_repairs_count",
    )

    @api.depends("repair_ids")
    def _compute_repairs_count(self):  # clean-room bridge
        Repair = self.env["repair.order"].sudo()
        for ticket in self:
            ticket.repairs_count = Repair.search_count([("ticket_id", "=", ticket.id)])

    def _prepare_repairs_default_value(self):  # clean-room bridge
        self.ensure_one()
        values = {
            "default_partner_id": self.partner_id.id,
            "default_ticket_id": self.id,
            "default_company_id": self.company_id.id or self.env.company.id,
            "default_description": self.name,
            "default_sale_order_id": self.sale_order_id.id or False,
            "default_internal_notes": self.description or False,
        }
        latest_picking = self.picking_ids.sorted("id")[-1:]
        if latest_picking:
            values["default_repair_picking_id"] = latest_picking.id
        return values

    def action_view_repairs(self):
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id(
            "repair.action_repair_order_tree"
        )
        action.update(
            {
                "name": "Repairs",
                "domain": [("id", "in", self.repair_ids.ids)],
                "context": {"create": False},
            }
        )
        if len(self.repair_ids) == 1:
            action.update(
                {
                    "res_id": self.repair_ids.id,
                    "views": [(False, "form")],
                    "view_mode": "form",
                }
            )
        else:
            action.update(
                {
                    "res_id": False,
                    "views": [(False, "list"), (False, "form")],
                    "view_mode": "list,form",
                }
            )
        return action

    def action_repair_order_form(self):  # clean-room bridge
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id(
            "helpdesk_repair.action_repair_order_form"
        )
        action.update(
            {
                "name": "Repair",
                "res_id": False,
                "view_mode": "form",
                "views": [(False, "form")],
                "context": self._prepare_repairs_default_value(),
            }
        )
        return action
