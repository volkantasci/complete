# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""A fiscal year that reaches into a stored period would renumber printed books: refused."""

from odoo import api, models
from odoo.exceptions import ValidationError
from odoo.tools import format_date


class AccountFiscalYear(models.Model):
    _inherit = "account.fiscal.year"

    def _tr_book_check_stored(self, spans):
        for company, date_from in spans:
            if not company:
                continue
            until = company._tr_book_stored_date()
            if until and date_from <= until:
                raise ValidationError(
                    self.env._(
                        "The legal books of %(company)s are numbered and stored up to "
                        "%(until)s: a fiscal year starting on or before that day would change "
                        "their numbering. Define or change fiscal years after it only.",
                        company=company._tr_book_root().display_name,
                        until=format_date(self.env, until),
                    )
                )

    @api.model_create_multi
    def create(self, vals_list):
        years = super().create(vals_list)
        years._tr_book_check_stored([(year.company_id, year.date_from) for year in years])
        return years

    def write(self, vals):
        if {"date_from", "date_to", "company_id"} & set(vals):
            self._tr_book_check_stored([(year.company_id, year.date_from) for year in self])
        res = super().write(vals)
        if {"date_from", "date_to", "company_id"} & set(vals):
            self._tr_book_check_stored([(year.company_id, year.date_from) for year in self])
        return res

    def unlink(self):
        self._tr_book_check_stored([(year.company_id, year.date_from) for year in self])
        return super().unlink()
