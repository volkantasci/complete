# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Numbering of the journal entries per fiscal year, stored when the period is locked.

The legal books belong to the legal entity: the root company of a company and its branches.
Numbers, fiscal years, the lock date and the stored date are those of the root company; the
entries of the branches are numbered with those of the root.
"""

from datetime import date

from odoo import fields, models
from odoo.exceptions import UserError

# The Community lock dates that close every journal: the books freeze up to the later of them.
BOOK_LOCK_FIELDS = ("fiscalyear_lock_date", "hard_lock_date")
# The context key that lets the module write its own stored fields.
BOOK_WRITE_FLAG = "complete_l10n_tr_books_store"

# The entries of a fiscal year with their numbers: stored ones keep theirs, the others follow
# the highest stored number in the order of date, then of posting (an entry without posting
# order first), then of id.
NUMBERS_SQL = """
    WITH scope AS (
        SELECT id, date, COALESCE(tr_book_posting_seq, -1) AS seq, tr_book_entry_no AS stored
          FROM account_move
         WHERE company_id = ANY(%(companies)s)
           AND state = 'posted'
           AND date BETWEEN %(date_from)s AND %(date_to)s
    ), top AS (
        SELECT COALESCE(MAX(stored), 0) AS highest FROM scope
    )
    SELECT scope.id, scope.date,
           COALESCE(scope.stored, top.highest + row_number() OVER (
               PARTITION BY scope.stored IS NULL ORDER BY scope.date, scope.seq, scope.id
           )) AS number
      FROM scope, top
"""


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
        if "tr_book_stored_until" in vals and not self.env.context.get(BOOK_WRITE_FLAG):
            raise UserError(
                self.env._("The date up to which the legal books are stored cannot be changed.")
            )
        res = super().write(vals)
        if any(name in vals for name in BOOK_LOCK_FIELDS):
            for root in self.sudo().root_id:
                root._tr_book_store_numbers()
        return res

    # -- the legal entity -------------------------------------------------------------------

    def _tr_book_root(self):
        """The root company, whose books hold the entries of its branches."""
        self.ensure_one()
        return self.sudo().root_id or self.sudo()

    def _tr_book_companies(self):
        """The root company and all its branches."""
        root = self._tr_book_root()
        return (
            self.env["res.company"]
            .sudo()
            .with_context(active_test=False)
            .search([("id", "child_of", root.id)])
        )

    def _tr_book_lock_date(self):
        """The date up to which every journal of the legal entity is locked, or None: the
        global and hard lock dates as Community applies them (over the parent companies,
        without user exceptions)."""
        root = self._tr_book_root()
        lock = max(
            root._get_user_lock_date("fiscalyear_lock_date", ignore_exceptions=True),
            *(company.hard_lock_date or date.min for company in root.parent_ids),
        )
        return lock if lock != date.min else None

    def _tr_book_stored_date(self):
        return self._tr_book_root().tr_book_stored_until

    def _tr_book_fiscal_year(self, day):
        """The first and last day of the legal entity's fiscal year holding ``day``."""
        bounds = self._tr_book_root().compute_fiscalyear_dates(day)
        return bounds["date_from"], bounds["date_to"]

    # -- numbers ----------------------------------------------------------------------------

    def _tr_book_number_params(self, date_from, date_to):
        self.env["account.move"].flush_model(
            ["state", "date", "company_id", "tr_book_entry_no", "tr_book_posting_seq"]
        )
        return {
            "companies": self._tr_book_companies().ids,
            "date_from": date_from,
            "date_to": date_to,
        }

    def _tr_book_entry_numbers(self, date_from, date_to, move_ids=None):
        """The journal entry number of the posted entries of the fiscal year from
        ``date_from`` to ``date_to`` (only ``move_ids`` when given), as ``{move id: number}``.
        """
        params = self._tr_book_number_params(date_from, date_to)
        query = f"SELECT id, number FROM ({NUMBERS_SQL}) numbered"
        if move_ids is not None:
            query += " WHERE id = ANY(%(move_ids)s)"
            params["move_ids"] = list(move_ids)
        self.env.cr.execute(query, params)
        return dict(self.env.cr.fetchall())

    def _tr_book_entry_number_of(self, move):
        """The number of one posted entry: its stored number, or its rank after the highest
        stored number of its fiscal year."""
        if move.tr_book_entry_no:
            return move.tr_book_entry_no
        date_from, date_to = self._tr_book_fiscal_year(move.date)
        params = self._tr_book_number_params(date_from, date_to)
        params["move_id"] = move.id
        self.env.cr.execute(
            """
            WITH scope AS (
                SELECT id, date, COALESCE(tr_book_posting_seq, -1) AS seq,
                       tr_book_entry_no AS stored
                  FROM account_move
                 WHERE company_id = ANY(%(companies)s)
                   AND state = 'posted'
                   AND date BETWEEN %(date_from)s AND %(date_to)s
            ), me AS (
                SELECT date, seq, id FROM scope WHERE id = %(move_id)s
            )
            SELECT (SELECT COALESCE(MAX(stored), 0) FROM scope)
                 + (SELECT COUNT(*) FROM scope, me
                     WHERE scope.stored IS NULL
                       AND (scope.date, scope.seq, scope.id) <= (me.date, me.seq, me.id))
              FROM me
            """,
            params,
        )
        row = self.env.cr.fetchone()
        return row[0] if row else 0

    def _tr_book_store_numbers(self):
        """Store the numbers of the posted entries of the legal entity up to its lock date."""
        root = self._tr_book_root()
        lock = root._tr_book_lock_date()
        if not lock:
            return
        cr = self.env.cr
        self.env["res.company"].flush_model(["tr_book_stored_until"])
        # one storing at a time per legal entity; the stored date read under the lock
        cr.execute(
            "SELECT tr_book_stored_until FROM res_company WHERE id = %s FOR UPDATE", [root.id]
        )
        stored_until = cr.fetchone()[0]
        if stored_until and lock <= stored_until:
            return
        self.env["account.move"].flush_model()
        companies = root._tr_book_companies().ids
        # each round stores the fiscal year of the next unstored entry, so that a lock far in
        # the future costs one round per year that has entries, not per calendar year
        while True:
            cr.execute(
                """
                SELECT MIN(date) FROM account_move
                 WHERE company_id = ANY(%s) AND state = 'posted'
                   AND tr_book_entry_no IS NULL AND date <= %s
                """,
                [companies, lock],
            )
            day = cr.fetchone()[0]
            if not day:
                break
            year_from, year_to = root._tr_book_fiscal_year(day)
            params = root._tr_book_number_params(year_from, year_to)
            params["lock"] = lock
            cr.execute(
                f"""
                UPDATE account_move AS move
                   SET tr_book_entry_no = numbered.number
                  FROM ({NUMBERS_SQL}) AS numbered
                 WHERE move.id = numbered.id
                   AND move.tr_book_entry_no IS NULL
                   AND move.date <= %(lock)s
                """,
                params,
            )
        self.env["account.move"].invalidate_model(["tr_book_entry_no", "tr_book_entry_number"])
        root.with_context(**{BOOK_WRITE_FLAG: True}).write({"tr_book_stored_until": lock})
        root.flush_recordset(["tr_book_stored_until"])
