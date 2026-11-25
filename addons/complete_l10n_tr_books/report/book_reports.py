# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""The QWeb (HTML and PDF) renderers of the three books."""

from odoo import models


class CompleteTrBookReportBase(models.AbstractModel):
    _name = "report.complete_l10n_tr_books.book_base"
    _description = "Turkish Legal Book Report"

    _tr_data_method = None

    def _tr_wizard(self, docids, data):
        wizards = self.env["complete.tr.book.wizard"]
        if data and data.get("wizard_id"):
            return wizards.browse(data["wizard_id"])
        return wizards.browse(docids)

    def _get_report_values(self, docids, data=None):
        wizard = self._tr_wizard(docids, data)
        wizard.ensure_one()
        return {
            "doc_ids": wizard.ids,
            "doc_model": wizard._name,
            "docs": wizard,
            "book": getattr(wizard, self._tr_data_method)(),
        }


class CompleteTrJournalBookReport(models.AbstractModel):
    _name = "report.complete_l10n_tr_books.report_journal_book"
    _inherit = "report.complete_l10n_tr_books.book_base"
    _description = "Journal (Yevmiye Defteri)"

    _tr_data_method = "_tr_journal_data"


class CompleteTrLedgerBookReport(models.AbstractModel):
    _name = "report.complete_l10n_tr_books.report_ledger_book"
    _inherit = "report.complete_l10n_tr_books.book_base"
    _description = "General Ledger (Defter-i Kebir)"

    _tr_data_method = "_tr_ledger_data"


class CompleteTrTrialBookReport(models.AbstractModel):
    _name = "report.complete_l10n_tr_books.report_trial_book"
    _inherit = "report.complete_l10n_tr_books.book_base"
    _description = "Trial Balance (Mizan)"

    _tr_data_method = "_tr_trial_data"
