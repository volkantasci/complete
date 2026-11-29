# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).
from odoo import api, models


class IrModuleModule(models.Model):
    _inherit = "ir.module.module"

    @api.model
    def _load_module_terms(self, modules, langs, overwrite=False):
        """Loading the account terms (a language installed later, or an update
        of account) puts back core's names of the account groups; give them
        this module's names again."""
        res = super()._load_module_terms(modules, langs, overwrite=overwrite)
        if {"account", "account_usability"}.intersection(modules):
            self.env["res.groups"]._account_usability_translate_group_names(langs)
        return res
