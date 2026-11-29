# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""The journal entry number of the legal books (madde no) and the guard of stored periods."""

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_date

from .res_company import BOOK_WRITE_FLAG

POSTING_SEQUENCE = "complete_l10n_tr_books_posting_seq"
PROTECTED_FIELDS = {"tr_book_entry_no", "tr_book_posting_seq"}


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
        todo = self.filtered(
            lambda m: not m.tr_book_entry_no and m.state == "posted" and m.id and m.date
        )
        for move in self - todo:
            move.tr_book_entry_number = move.tr_book_entry_no
        if len(todo) == 1:
            todo.tr_book_entry_number = todo.company_id._tr_book_entry_number_of(todo)
            return
        years = {}
        for move in todo:
            root = move.company_id._tr_book_root()
            key = (root, *root._tr_book_fiscal_year(move.date))
            years.setdefault(key, self.browse())
            years[key] |= move
        for (root, date_from, date_to), moves in years.items():
            numbers = root._tr_book_entry_numbers(date_from, date_to, move_ids=moves.ids)
            for move in moves:
                move.tr_book_entry_number = numbers.get(move.id, 0)

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.context.get(BOOK_WRITE_FLAG):
            for vals in vals_list:
                self._tr_book_check_protected(vals)
        moves = super().create(vals_list)
        moves._tr_book_after_create()
        return moves

    def _tr_book_after_create(self):
        """An entry created posted (without _post, which Community refuses today but a module
        may do): it takes its place in the posting order and is checked like a posting."""
        posted = self.filtered(lambda m: m.state == "posted")
        if posted:
            posted._tr_book_take_posting_places()
            posted._tr_book_check_stored_period()

    def _post(self, soft=True):
        posted = super()._post(soft=soft)
        posted._tr_book_take_posting_places()
        return posted

    def _tr_book_check_protected(self, vals):
        protected = PROTECTED_FIELDS & set(vals)
        if protected:
            raise UserError(
                self.env._(
                    "The legal book fields %(fields)s are set by the books themselves.",
                    fields=", ".join(sorted(protected)),
                )
            )

    def _tr_book_take_posting_places(self):
        """Give the entries the next places in the posting order, in the order of ``self``,
        in one statement."""
        if not self:
            return
        self.env.cr.execute(
            f"""
            UPDATE account_move AS move
               SET tr_book_posting_seq = placed.place
              FROM (
                    SELECT id, nextval('{POSTING_SEQUENCE}') AS place
                      FROM (
                            SELECT id, ord
                              FROM unnest(%s::int[]) WITH ORDINALITY AS given(id, ord)
                          ORDER BY ord
                           ) AS ordered
                   ) AS placed
             WHERE move.id = placed.id
            """,
            [self.ids],
        )
        self.invalidate_recordset(["tr_book_posting_seq", "tr_book_entry_number"])

    def write(self, vals):
        if not self.env.context.get(BOOK_WRITE_FLAG):
            self._tr_book_check_protected(vals)
        if "date" in vals:
            self._tr_book_check_stored_date(fields.Date.to_date(vals["date"]))
        reset = "state" in vals and vals["state"] != "posted"
        if reset:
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
        if reset:
            # a reset entry leaves the posting order; posting it again gives a new place
            self.flush_recordset(["state"])
            self.env.cr.execute(
                "UPDATE account_move SET tr_book_posting_seq = NULL "
                "WHERE id = ANY(%s) AND state != 'posted'",
                [self.ids],
            )
            self.invalidate_recordset(["tr_book_posting_seq", "tr_book_entry_number"])
        if "state" in vals or "date" in vals:
            self._tr_book_check_stored_period()
        return res

    def _tr_book_check_stored_date(self, new_date):
        """Refuse to redate an entry with a stored number, whatever the lock dates say now
        (a lowered lock date, a lock date exception, or a write that passes the read-only
        check of posted entries, as a bank statement line does)."""
        moved = self.filtered(lambda m: m.tr_book_entry_no and m.date != new_date)
        if moved:
            raise UserError(
                self.env._(
                    "The entry %(entry)s is printed in the legal books with the number "
                    "%(number)s on %(date)s: its date cannot change. Post a correcting entry in "
                    "an open period instead.",
                    entry=moved[0].display_name,
                    number=moved[0].tr_book_entry_no,
                    date=format_date(self.env, moved[0].date),
                )
            )

    def _tr_book_check_stored_period(self):
        """Refuse a posted entry without a stored number inside a stored period."""
        for move in self:
            if move.state != "posted" or move.tr_book_entry_no:
                continue
            until = move.company_id._tr_book_stored_date()
            if until and move.date <= until:
                raise UserError(
                    self.env._(
                        "The legal books of %(company)s are numbered and stored up to "
                        "%(until)s: the entry %(entry)s dated %(date)s cannot be posted in that "
                        "period. Date it in an open period.",
                        company=move.company_id._tr_book_root().display_name,
                        until=format_date(self.env, until),
                        entry=move.display_name,
                        date=format_date(self.env, move.date),
                    )
                )
