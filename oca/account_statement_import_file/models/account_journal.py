# Copyright 2004-2020 Odoo S.A.
# Copyright 2020 Akretion France (http://www.akretion.com/)
# @author: Alexis de Lattre <alexis.delattre@akretion.com>
# Licence LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo import api, models


class AccountJournal(models.Model):
    _inherit = "account.journal"

    @api.model
    def default_get(self, fields_list):
        defaults = super().default_get(fields_list)
        # A new journal is fed by file import as soon as a format module is there.
        if self._get_bank_statements_available_import_formats():
            defaults["bank_statements_source"] = "file_import_oca"
        return defaults

    def _get_bank_statements_available_import_formats(self):
        """Names of the file formats that can be imported; each format module
        adds its own (for instance "CAMT") to the list returned by super()."""
        return []

    def _get_bank_statements_available_sources(self):
        sources = super()._get_bank_statements_available_sources()
        format_names = sorted(self._get_bank_statements_available_import_formats())
        if format_names:
            label = self.env._("Import (OCA) (%s)", ", ".join(format_names))
            sources.insert(0, ("file_import_oca", label))
        return sources

    def import_account_statement(self):
        """return action to import bank/cash statements.
        This button should be called only on journals with type =='bank'"""
        action = self.env["ir.actions.actions"]._for_xml_id(
            "account_statement_import_file.account_statement_import_action"
        )
        action["context"] = {"journal_id": self.id}
        return action
