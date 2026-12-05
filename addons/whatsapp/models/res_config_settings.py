# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import models


class ResConfigSettingsWhatsApp(models.TransientModel):
    _inherit = "res.config.settings"

    def action_open_whatsapp_accounts(self):
        return self.env["ir.actions.actions"]._for_xml_id("whatsapp.action_whatsapp_account")
