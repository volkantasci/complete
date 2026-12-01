# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class PortalShare(models.TransientModel):
    _inherit = "portal.share"

    def action_send_mail(self):
        for wizard in self:
            if wizard.res_model == "helpdesk.ticket" and wizard.res_id and wizard.partner_ids:
                ticket = self.env["helpdesk.ticket"].browse(wizard.res_id).exists()
                if ticket:
                    ticket.message_subscribe(partner_ids=wizard.partner_ids.ids)
        return super().action_send_mail()
