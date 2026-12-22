# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import api, fields, models


class HelpdeskTicket(models.Model):  # clean-room bridge
    _inherit = "helpdesk.ticket"

    invoice_ids = fields.Many2many(
        "account.move",
        string="Credit Notes",
        copy=False,
    )
    invoices_count = fields.Integer(
        string="Credit Notes Count",
        compute="_compute_credit_notes_count",
    )

    @api.depends("invoice_ids")
    def _compute_credit_notes_count(self):  # clean-room bridge
        for ticket in self:
            ticket.invoices_count = len(ticket.invoice_ids)  # clean-room bridge

    def action_view_credit_notes(self):  # clean-room bridge
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id(
            "account.action_move_out_refund_type"
        )
        action.update(
            {
                "name": "Credit Notes",
                "domain": [("id", "in", self.invoice_ids.ids)],
                "context": {"create": False, "default_move_type": "out_refund"},
            }
        )
        if len(self.invoice_ids) == 1:
            action.update(
                {
                    "res_id": self.invoice_ids.id,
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
