# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models

# Vendor marketing wording that must not appear in the Apps catalog.  The CE
# ``website`` module ships with an Enterprise sales summary even when no
# Enterprise code is installed; replace it with a neutral product summary
# (including its Turkish UI label).
COMPLETE_APP_NEUTRAL_SUMMARIES = {
    "website": {
        "en_US": "Website builder",
        "tr_TR": "Web sitesi oluşturucu",
    },
}


class IrModuleModule(models.Model):
    _inherit = "ir.module.module"

    @api.model
    def _complete_sanitize_app_catalog(self):
        """Remove vendor to_buy placeholders and neutralise EE marketing text."""
        IrModule = self.env["ir.module.module"].sudo()
        # These records only exist to advertise Odoo Enterprise purchases. Once
        # a local Complete/OCA module provides the technical name, update_list()
        # clears to_buy; any remaining to_buy record has no local implementation
        # and must not be offered as an Upgrade card.
        stubs = IrModule.search([("to_buy", "=", True)])
        if stubs:
            stubs.unlink()

        for module_name, neutral_by_lang in COMPLETE_APP_NEUTRAL_SUMMARIES.items():
            module = IrModule.search([("name", "=", module_name)], limit=1)
            if not module:
                continue
            for lang in [code for code, _name in self.env["res.lang"].get_installed()] or ["en_US"]:
                module_lang = module.with_context(lang=lang)
                neutral = neutral_by_lang.get(lang, neutral_by_lang["en_US"])
                if module_lang.summary != neutral:
                    module_lang.write({"summary": neutral})
        return True

    @api.model
    def update_list(self):
        res = super().update_list()
        # Running the Apps list update re-reads vendor manifests; always
        # re-apply the catalog clean-up afterwards.
        self._complete_sanitize_app_catalog()
        return res

    @api.model
    def _update_translations(self, filter_lang=None, overwrite=False):
        res = super()._update_translations(filter_lang=filter_lang, overwrite=overwrite)
        # Activating/importing a language re-loads manifest summaries (e.g. the
        # Turkish "Kurumsal web sitesi oluşturucu" for website); re-apply the
        # neutral catalog copy after the translation import.
        self._complete_sanitize_app_catalog()
        return res

    @api.model
    def _load_non_installed_modules_manifest_terms(self, langs):
        res = super()._load_non_installed_modules_manifest_terms(langs)
        self._complete_sanitize_app_catalog()
        return res
