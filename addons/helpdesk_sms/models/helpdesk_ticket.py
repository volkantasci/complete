# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


class HelpdeskTicketSms(models.Model):
    _inherit = "helpdesk.ticket"

    def _send_sms(self):
        for ticket in self:
            template = ticket.stage_id.sms_template_id
            if ticket.partner_id and template:
                ticket._message_sms_with_template(
                    template=template,
                    partner_ids=ticket.partner_id.ids,
                )

    @api.model_create_multi
    def create(self, vals_list):
        created_tickets = super().create(vals_list)
        created_tickets._send_sms()
        return created_tickets

    def write(self, vals):
        res = super().write(vals)
        if "stage_id" in vals:
            self._send_sms()
        return res
