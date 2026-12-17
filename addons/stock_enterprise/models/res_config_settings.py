# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    module_whatsapp_stock = fields.Boolean(string="WhatsApp Confirmation")

    @api.model
    def _whatsapp_stock_module_ready(self):
        module = self.env["ir.module.module"].sudo()._get("whatsapp_stock")
        return bool(module) and module.state in ("installed", "to install", "to upgrade")

    @api.onchange("stock_confirmation_type", "stock_text_confirmation")
    def _onchange_stock_confirmation_fields(self):
        result = super()._onchange_stock_confirmation_fields()
        if self.stock_confirmation_type == "whatsapp":
            self.module_whatsapp_stock = self._whatsapp_stock_module_ready()
        return result

    def _install_modules(self, modules):
        if modules:
            modules = modules.filtered(lambda module: module and module.exists())
        return super()._install_modules(modules)
