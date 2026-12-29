# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models
from odoo.exceptions import UserError


class AccountMove(models.Model):
    _inherit = "account.move"

    followup_reminder_count = fields.Integer(
        string="Reminders",
        compute="_compute_followup_reminder_count",
        help="Number of credit control lines generated for this invoice.",
    )
    followup_last_reminder_date = fields.Date(
        string="Last Reminder",
        compute="_compute_followup_reminder_count",
    )

    @api.depends("credit_control_line_ids", "credit_control_line_ids.state")
    def _compute_followup_reminder_count(self):
        for move in self:
            lines = move.credit_control_line_ids
            move.followup_reminder_count = len(lines)
            sent = lines.filtered(lambda line: line.state == "sent" and line.date_sent)
            move.followup_last_reminder_date = (
                max(sent.mapped("date_sent")) if sent else False
            )

    def action_followup_send_reminder(self):
        """Open the reminder wizard for the selected customer invoices."""
        self.ensure_one()
        if self.move_type != "out_invoice" or self.state != "posted":
            raise UserError(
                self.env._("Reminders can only be sent for posted customer invoices.")
            )
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Send Reminder"),
            "res_model": "complete.followup.reminder.wizard",
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "new",
            "context": {
                "default_invoice_ids": [(6, 0, self.ids)],
                "default_partner_ids": [(6, 0, self.partner_id.ids)],
            },
        }
