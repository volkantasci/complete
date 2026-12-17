# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models  # stock-ent


class ResConfigSettings(models.TransientModel):  # stock-ent
    _inherit = "res.config.settings"  # stock-ent

    module_whatsapp_stock = fields.Boolean(string="WhatsApp Confirmation")  # stock-ent

    @api.model
    def _whatsapp_stock_module_ready(self):  # stock-ent
        module = self.env["ir.module.module"].sudo()._get("whatsapp_stock")  # stock-ent
        return bool(module) and module.state in ("installed", "to install", "to upgrade")

    @api.onchange("stock_confirmation_type", "stock_text_confirmation")
    def _onchange_stock_confirmation_fields(self):  # stock-ent
        result = super()._onchange_stock_confirmation_fields()  # stock-ent
        if self.stock_confirmation_type == "whatsapp":  # stock-ent
            self.module_whatsapp_stock = self._whatsapp_stock_module_ready()  # stock-ent
        return result

    def _install_modules(self, modules):  # stock-ent
        if modules:
            modules = modules.filtered(lambda module: module and module.exists())  # stock-ent
        return super()._install_modules(modules)  # stock-ent
