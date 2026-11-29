# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""The trial balance of the year after a closing, without a closing, and from an opening
entry (claims B1 and B2 of the Türkiye 1 review). Needs complete_l10n_tr_closing for the
closed case; skipped when that module is not installed."""

import unittest
from datetime import date

from odoo.fields import Command
from odoo.tests import tagged

from .common import TrBooksCase

FY_FROM = date(2026, 1, 1)
FY_TO = date(2026, 12, 31)
KEYS = ("debit", "credit", "debit_balance", "credit_balance")


@tagged("post_install_l10n", "post_install", "-at_install")
class TestClosingCases(TrBooksCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.template = cls.env.ref(
            "complete_l10n_tr_closing.tr_year_end_template", raise_if_not_found=False
        )
        if not cls.template:
            raise unittest.SkipTest("complete_l10n_tr_closing is not installed")
        ref = cls.env["account.chart.template"].with_company(cls.company).ref
        cls.profit_590 = ref("tr590")
        cls.profits_570 = ref("tr570")

    # -- the three cases ----------------------------------------------------------------------

    def earlier_year(self):
        """2025: a capital of 10 000 paid in cash and a cash sale of 1 200 (a profit)."""
        self.entry(date(2025, 1, 2), self.cash, self.capital, 10000.0, label="Capital")
        self.entry(date(2025, 6, 1), self.cash, self.sales, 1200.0, label="Sale 2025")

    def current_year(self):
        self.entry(date(2026, 2, 1), self.bank, self.cash, 300.0, label="Deposit 2026")

    def close_earlier_year(self):
        """The Turkish year-end steps of complete_l10n_tr_closing on 2025, every step posted:
        the closing entry on 31.12.2025 and the opening entry on 01.01.2026."""
        closing = self.env["account.fiscalyear.closing"]._tr_open_year(2025, self.company)
        for step in closing.move_config_ids.sorted("sequence"):
            step.action_tr_generate()
            if step.tr_state == "draft":
                step.action_tr_post()
        opening = closing.move_config_ids.filtered(lambda s: s.tr_step == "opening").move_id
        self.assertEqual(opening.state, "posted")
        self.assertEqual(opening.date, FY_FROM)
        return opening

    def opening_entry(self):
        """A company that starts its books with an opening entry on the first day."""
        move = self.env["account.move"].create(
            {
                "move_type": "entry",
                "date": FY_FROM,
                "journal_id": self.misc.id,
                "ref": "Opening",
                "line_ids": [
                    Command.create({"account_id": self.cash.id, "debit": 11200.0}),
                    Command.create({"account_id": self.capital.id, "credit": 10000.0}),
                    Command.create({"account_id": self.profits_570.id, "credit": 1200.0}),
                ],
            }
        )
        move.action_post()
        return move

    # -- helpers ------------------------------------------------------------------------------

    def trial(self, **vals):
        vals.setdefault("trial_level", "detail")
        return self.wizard("trial", FY_FROM, FY_TO, **vals)._tr_trial_data()

    def journal_totals(self):
        book = self.wizard("journal", FY_FROM, FY_TO)._tr_journal_data()
        return book["debit"], book["credit"]

    def printed(self, book):
        """``{code: (debit, credit, debit balance, credit balance)}`` of the printed rows."""
        return {row["code"]: tuple(round(row[key], 2) for key in KEYS) for row in book["rows"]}

    def assert_totals(self, book, total, balance):
        totals = book["totals"]
        self.assertEqual(
            tuple(round(totals[key], 2) for key in KEYS), (total, total, balance, balance)
        )

    def full_year_rows(self, last_line):
        """The 2026 rows when the 2025 balances are opened: cash, bank, capital and
        ``last_line`` (the earlier result), each counted once."""
        return {
            self.cash.code: (11200.0, 300.0, 10900.0, 0.0),
            self.bank.code: (300.0, 0.0, 300.0, 0.0),
            self.capital.code: (0.0, 10000.0, 0.0, 10000.0),
            last_line.code: (0.0, 1200.0, 0.0, 1200.0),
        }

    # -- B1: what the trial balance prints -------------------------------------------------------

    def test_b1_closed_by_closing_module(self):
        """The earlier year closed and opened by complete_l10n_tr_closing: the opening entry
        carries the balances; the opening "all" finds nothing more to bring (the closing entry
        brought every account of 2025 to zero), so nothing is counted twice."""
        self.earlier_year()
        self.close_earlier_year()
        self.current_year()
        expected = self.full_year_rows(self.profit_590)
        for mode in ("year", "all"):
            book = self.trial(opening_mode=mode)
            self.assertEqual(self.printed(book), expected, mode)
            self.assert_totals(book, 11500.0, 11200.0)
            self.assertFalse(book.get("brought_forward"), mode)

    def test_b1_earlier_year_not_closed(self):
        """No closing: the fiscal year alone prints the year's entries; "all" brings the
        balance-sheet accounts forward and the 2025 profit on the "current year earnings"
        account (not on 570/580: a choice for the accountant), each once."""
        self.earlier_year()
        self.current_year()
        book = self.trial(opening_mode="year")
        self.assertEqual(
            self.printed(book),
            {
                self.cash.code: (0.0, 300.0, 0.0, 300.0),
                self.bank.code: (300.0, 0.0, 300.0, 0.0),
            },
        )
        self.assert_totals(book, 300.0, 300.0)
        unaffected = self.company.get_unaffected_earnings_account()
        book = self.trial(opening_mode="all")
        self.assertEqual(self.printed(book), self.full_year_rows(unaffected))
        self.assertNotIn(self.sales.code, self.printed(book), "income is not carried forward")
        self.assert_totals(book, 11500.0, 11200.0)
        # the period totals: the same balances, the brought-forward ones in opening columns
        book = self.trial(opening_mode="all", trial_totals="period")
        self.assertEqual(round(book["totals"]["opening_debit"], 2), 11200.0)
        self.assertEqual(round(book["totals"]["opening_credit"], 2), 11200.0)
        self.assert_totals(book, 300.0, 11200.0)

    def test_b1_opening_entry_without_earlier_entries(self):
        """An opening entry on the first day and nothing before: both modes print the same."""
        self.opening_entry()
        self.current_year()
        expected = self.full_year_rows(self.profits_570)
        for mode in ("year", "all"):
            book = self.trial(opening_mode=mode)
            self.assertEqual(self.printed(book), expected, mode)
            self.assert_totals(book, 11500.0, 11200.0)

    # -- B2: the cumulative totals against the journal's totals ---------------------------------

    def assert_totals_are_journal(self):
        debit, credit = self.journal_totals()
        self.assertEqual((round(debit, 2), round(credit, 2)), (11500.0, 11500.0))
        for mode in ("year", "all"):
            for totals_mode in ("cumulative", "period"):
                book = self.trial(opening_mode=mode, trial_totals=totals_mode)
                msg = f"{mode} {totals_mode}"
                self.assertEqual(round(book["totals"]["debit"], 2), round(debit, 2), msg)
                self.assertEqual(round(book["totals"]["credit"], 2), round(credit, 2), msg)
                self.assertFalse(book.get("brought_forward"), msg)

    def test_b2_closed_totals_against_journal(self):
        """The earlier year closed: the opening entry is in the journal, the totals are the
        journal's in every mode."""
        self.earlier_year()
        self.close_earlier_year()
        self.current_year()
        self.assert_totals_are_journal()

    def test_b2_opening_entry_totals_against_journal(self):
        self.opening_entry()
        self.current_year()
        self.assert_totals_are_journal()

    def test_b2_not_closed_totals_against_journal(self):
        """Without an opening entry, the opening "all" counts the balances brought forward
        like an opening entry the journal does not hold: the cumulative totals exceed the
        journal's by exactly those balances, and the book says so (``brought_forward``)."""
        self.earlier_year()
        self.current_year()
        debit, credit = self.journal_totals()
        self.assertEqual((round(debit, 2), round(credit, 2)), (300.0, 300.0))
        book = self.trial(opening_mode="year")
        self.assertEqual(round(book["totals"]["debit"], 2), 300.0)
        self.assertFalse(book["brought_forward"])
        book = self.trial(opening_mode="all")
        self.assertEqual(round(book["brought_forward"], 2), 11200.0)
        self.assertEqual(round(book["totals"]["debit"], 2), 300.0 + 11200.0)
        self.assertEqual(round(book["totals"]["credit"], 2), 300.0 + 11200.0)
        # the period totals are the journal's, the brought-forward balances beside them
        book = self.trial(opening_mode="all", trial_totals="period")
        self.assertEqual(round(book["totals"]["debit"], 2), 300.0)
        self.assertEqual(round(book["totals"]["credit"], 2), 300.0)
