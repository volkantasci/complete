# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Numbering of the journal entries per fiscal year, stored when the period is locked."""

from odoo import fields, models

# The Community lock dates that close every journal: the books freeze up to the later of them.
BOOK_LOCK_FIELDS = ("fiscalyear_lock_date", "hard_lock_date")


class ResCompany(models.Model):
    _inherit = "res.company"

    tr_book_stored_until = fields.Date(
        string="Legal Book Numbers Stored Until",
        readonly=True,
        copy=False,
        help="The journal entry numbers of the legal books are stored up to this date, when "
        "the global or hard lock date reaches it; they do not change afterwards.",
    )

    def write(self, vals):
        res = super().write(vals)
        if any(name in vals for name in BOOK_LOCK_FIELDS):
            for company in self:
                company._tr_book_store_numbers()
        return res

    def _tr_book_lock_date(self):
        """The date up to which every journal of the company is locked, or None."""
        self.ensure_one()
        dates = [self[name] for name in BOOK_LOCK_FIELDS if self[name]]
        return max(dates) if dates else None

    def _tr_book_fiscal_year(self, day):
        """The first and last day of the fiscal year holding ``day``."""
        self.ensure_one()
        bounds = self.compute_fiscalyear_dates(day)
        return bounds["date_from"], bounds["date_to"]

    def _tr_book_entry_numbers(self, date_from, date_to):
        """The journal entry number of each posted entry of the fiscal year from ``date_from``
        to ``date_to``, as ``{move id: number}``.

        Stored numbers are kept; the other entries follow the highest stored number, in the
        order of their date, then of their posting.
        """
        self.ensure_one()
        self.env["account.move"].flush_model(
            ["state", "date", "company_id", "tr_book_entry_no", "tr_book_posting_seq"]
        )
        self.env.cr.execute(
            """
            SELECT id, tr_book_entry_no
              FROM account_move
             WHERE company_id = %s
               AND state = 'posted'
               AND date BETWEEN %s AND %s
          ORDER BY tr_book_entry_no IS NULL, tr_book_entry_no, date,
                   tr_book_posting_seq NULLS FIRST, id
            """,
            [self.id, date_from, date_to],
        )
        numbers = {}
        counter = 0
        for move_id, stored in self.env.cr.fetchall():
            if stored:
                counter = max(counter, stored)
                numbers[move_id] = stored
            else:
                counter += 1
                numbers[move_id] = counter
        return numbers

    def _tr_book_store_numbers(self):
        """Store the numbers of the posted entries up to the lock date."""
        self.ensure_one()
        lock = self._tr_book_lock_date()
        stored_until = self.tr_book_stored_until
        if not lock or (stored_until and lock <= stored_until):
            return
        self.env["account.move"].flush_model()
        self.env.cr.execute(
            """
            SELECT DISTINCT date
              FROM account_move
             WHERE company_id = %s
               AND state = 'posted'
               AND tr_book_entry_no IS NULL
               AND date <= %s
          ORDER BY date
            """,
            [self.id, lock],
        )
        years = []
        for (day,) in self.env.cr.fetchall():
            if not years or day > years[-1][1]:
                years.append(self._tr_book_fiscal_year(day))
        for year_from, year_to in years:
            numbers = self._tr_book_entry_numbers(year_from, year_to)
            self.env.cr.execute(
                """
                SELECT id
                  FROM account_move
                 WHERE company_id = %s
                   AND state = 'posted'
                   AND tr_book_entry_no IS NULL
                   AND date BETWEEN %s AND %s
                """,
                [self.id, year_from, min(year_to, lock)],
            )
            for (move_id,) in self.env.cr.fetchall():
                self.env.cr.execute(
                    "UPDATE account_move SET tr_book_entry_no = %s WHERE id = %s",
                    [numbers[move_id], move_id],
                )
        self.env["account.move"].invalidate_model(["tr_book_entry_no", "tr_book_entry_number"])
        # super().write: storing is no lock change
        super(ResCompany, self.sudo()).write({"tr_book_stored_until": lock})
