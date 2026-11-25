# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""The journal entry number of the legal books (madde no) and the guard of stored periods."""

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_date

POSTING_SEQUENCE = "complete_l10n_tr_books_posting_seq"


class AccountMove(models.Model):
    _inherit = "account.move"

    tr_book_posting_seq = fields.Integer(
        string="Posting Order",
        readonly=True,
        copy=False,
        index=True,
        help="The place of the entry in the order of posting; the legal books number the "
        "entries of a same date in this order.",
    )
    tr_book_entry_no = fields.Integer(
        string="Stored Journal Entry No.",
        readonly=True,
        copy=False,
        index="btree_not_null",
        help="Set when the period of the entry is locked; it does not change afterwards.",
    )
    tr_book_entry_number = fields.Integer(
        string="Journal Entry No.",
        compute="_compute_tr_book_entry_number",
        help="The article number of the entry in the journal (Yevmiye Defteri) of its fiscal "
        "year: stored once the period is locked, computed from the date and the posting order "
        "until then.",
    )

    def init(self):
        super().init()
        self.env.cr.execute(f"CREATE SEQUENCE IF NOT EXISTS {POSTING_SEQUENCE}")

    @api.depends("state", "date", "tr_book_entry_no")
    def _compute_tr_book_entry_number(self):
        found = {}
        for move in self:
            if move.tr_book_entry_no:
                move.tr_book_entry_number = move.tr_book_entry_no
                continue
            if move.state != "posted" or not move.id or not move.date:
                move.tr_book_entry_number = 0
                continue
            company = move.company_id
            bounds = company.compute_fiscalyear_dates(move.date)
            key = (company.id, bounds["date_from"], bounds["date_to"])
            if key not in found:
                found[key] = company._tr_book_entry_numbers(bounds["date_from"], bounds["date_to"])
            move.tr_book_entry_number = found[key].get(move.id, 0)

    def _post(self, soft=True):
        posted = super()._post(soft=soft)
        posted._tr_book_take_posting_places()
        return posted

    def _tr_book_take_posting_places(self):
        """Give each entry the next place in the posting order, in the order of ``self``."""
        if not self:
            return
        cr = self.env.cr
        for move in self:
            cr.execute(
                f"UPDATE account_move SET tr_book_posting_seq = nextval('{POSTING_SEQUENCE}') "
                "WHERE id = %s",
                [move.id],
            )
        self.invalidate_recordset(["tr_book_posting_seq", "tr_book_entry_number"])

    def write(self, vals):
        if "state" in vals and vals["state"] != "posted":
            stored = self.filtered("tr_book_entry_no")
            if stored:
                raise UserError(
                    self.env._(
                        "The entry %(entry)s is printed in the legal books with the number "
                        "%(number)s: it cannot be reset. Post a correcting entry in an open "
                        "period instead.",
                        entry=stored[0].display_name,
                        number=stored[0].tr_book_entry_no,
                    )
                )
        res = super().write(vals)
        if "state" in vals or "date" in vals:
            self._tr_book_check_stored_period()
        return res

    def _tr_book_check_stored_period(self):
        """Refuse a posted entry without a stored number inside a stored period."""
        for move in self:
            if move.state != "posted" or move.tr_book_entry_no:
                continue
            until = move.company_id.sudo().tr_book_stored_until
            if until and move.date <= until:
                raise UserError(
                    self.env._(
                        "The legal books of %(company)s are numbered and stored up to "
                        "%(until)s: the entry %(entry)s dated %(date)s cannot be posted in that "
                        "period. Date it in an open period.",
                        company=move.company_id.display_name,
                        until=format_date(self.env, until),
                        entry=move.display_name,
                        date=format_date(self.env, move.date),
                    )
                )
