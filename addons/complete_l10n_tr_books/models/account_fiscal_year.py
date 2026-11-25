# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""A change of fiscal years that would move the fiscal year of a stored entry would renumber
printed books: refused. A change that leaves those years as they are (e.g. defining the
calendar year the company already used) is allowed."""

from dateutil.relativedelta import relativedelta
from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import format_date


class AccountFiscalYear(models.Model):
    _inherit = "account.fiscal.year"

    def _tr_book_stored_years(self, spans):
        """``{(root, day): (first day, last day)}``: the fiscal year of each day that holds a
        stored entry of a root company, near the given ``[(company, date_from, date_to)]``
        (one year around them, which is as far as a defined year moves the default years)."""
        found = {}
        for company, date_from, date_to in spans:
            if not company or company.sudo().parent_id:
                continue  # the books follow the root company's fiscal years only
            until = company._tr_book_stored_date()
            if not until:
                continue
            self.env["account.move"].flush_model(["date", "tr_book_entry_no", "company_id"])
            self.env.cr.execute(
                """
                SELECT DISTINCT date FROM account_move
                 WHERE company_id = ANY(%s) AND tr_book_entry_no IS NOT NULL
                   AND date BETWEEN %s AND %s
                """,
                [
                    company._tr_book_companies().ids,
                    date_from - relativedelta(years=1),
                    min(date_to + relativedelta(years=1), until),
                ],
            )
            for (day,) in self.env.cr.fetchall():
                found[(company, day)] = company._tr_book_fiscal_year(day)
        return found

    def _tr_book_compare(self, before):
        for (company, day), bounds in before.items():
            if company._tr_book_fiscal_year(day) != bounds:
                raise ValidationError(
                    self.env._(
                        "The legal books of %(company)s are numbered and stored up to "
                        "%(until)s: this change of fiscal years would move the fiscal year of "
                        "the entries of %(day)s and change their numbering.",
                        company=company.display_name,
                        until=format_date(self.env, company._tr_book_stored_date()),
                        day=format_date(self.env, day),
                    )
                )

    def _tr_book_spans(self, vals=None):
        spans = [(year.company_id, year.date_from, year.date_to) for year in self]
        if vals:
            spans += [
                (
                    self.env["res.company"].browse(vals.get("company_id")) or year.company_id,
                    vals.get("date_from")
                    and min(year.date_from, _date(vals["date_from"]))
                    or year.date_from,
                    vals.get("date_to")
                    and max(year.date_to, _date(vals["date_to"]))
                    or year.date_to,
                )
                for year in self
            ]
        return spans

    @api.model_create_multi
    def create(self, vals_list):
        spans = [
            (
                self.env["res.company"].browse(vals.get("company_id")) or self.env.company,
                _date(vals["date_from"]),
                _date(vals["date_to"]),
            )
            for vals in vals_list
            if vals.get("date_from") and vals.get("date_to")
        ]
        before = self._tr_book_stored_years(spans)
        years = super().create(vals_list)
        self._tr_book_compare(before)
        return years

    def write(self, vals):
        if not {"date_from", "date_to", "company_id"} & set(vals):
            return super().write(vals)
        before = self._tr_book_stored_years(self._tr_book_spans(vals))
        res = super().write(vals)
        self._tr_book_compare(before)
        return res

    def unlink(self):
        before = self._tr_book_stored_years(self._tr_book_spans())
        res = super().unlink()
        self._tr_book_compare(before)
        return res


def _date(value):
    return fields.Date.to_date(value)
