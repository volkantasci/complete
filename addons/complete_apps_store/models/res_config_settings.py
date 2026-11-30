# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models
from odoo.exceptions import UserError

# Maps Community res.config.settings `module_<name>` toggles whose default
# technical names point at proprietary modules to their open-source Complete
# or OCA equivalents already shipped in the suite.
COMPLETE_SETTINGS_MODULE_MAP = {
    "account_budget": "mis_builder_budget",
    "account_extract": "complete_account_ocr",
    "hr_expense_extract": "complete_hr_expense_ocr",
    "hr_recruitment_extract": "complete_hr_recruitment_ocr",
    "currency_rate_live": "currency_rate_update",
    "account_batch_payment": "account_payment_order",
    "sale_commission": "sale_commission_oca",
    "quality_control_worksheet": "complete_worksheet",
    "maintenance_worksheet": "complete_worksheet",
}


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if not fields_list:
            return res
        IrModule = self.env["ir.module.module"].sudo()
        for ee_name, complete_name in COMPLETE_SETTINGS_MODULE_MAP.items():
            field_name = f"module_{ee_name}"
            if field_name in fields_list and field_name in self._fields:
                mapped = IrModule._get(complete_name)
                if mapped:
                    res[field_name] = mapped.state in ("installed", "to install", "to upgrade")
        return res

    @api.model
    def _install_modules(self, modules):
        stubs = modules.filtered("to_buy")
        if stubs:
            names = ", ".join(stubs.mapped("shortdesc") or stubs.mapped("name"))
            raise UserError(
                self.env._(
                    "The following optional external connectors are not included in this "
                    "installation: %s.",
                    names,
                )
            )
        return super()._install_modules(modules)

    def execute(self):
        result = super().execute()
        IrModule = self.env["ir.module.module"].sudo()
        mapped_to_install = IrModule
        for ee_name, complete_name in COMPLETE_SETTINGS_MODULE_MAP.items():
            field_name = f"module_{ee_name}"
            if field_name in self._fields and self[field_name]:
                mapped = IrModule._get(complete_name)
                if mapped and mapped.state == "uninstalled" and not mapped.to_buy:
                    mapped_to_install |= mapped
        if mapped_to_install:
            self.env.flush_all()
            self._install_modules(mapped_to_install)
            return {"type": "ir.actions.client", "tag": "reload"}
        return result
