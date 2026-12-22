# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import models


class MailComposeMessage(models.TransientModel):
    _inherit = "mail.compose.message"

    def action_send_mail(self):
        composed = [(wizard, wizard.body, wizard.attachment_ids.ids) for wizard in self]
        res = super().action_send_mail()  # clean-room bridge
        ticket_id = self.env.context.get("from_helpdesk_ticket")
        if ticket_id:
            ticket = self.env["helpdesk.ticket"].browse(ticket_id).exists()
            if ticket:
                for _wizard, body, attachment_ids in composed:
                    ticket.sudo().message_post(
                        body=body,
                        attachment_ids=attachment_ids,
                        subtype_xmlid="mail.mt_comment",
                    )
        return res
