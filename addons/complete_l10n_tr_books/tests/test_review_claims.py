# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Claims B3 to B8 of the Türkiye 1 review: stored entries keep their date, the hard lock date
stores, the Total of the trial balance, the currency notice, branch accounts, and the amounts
of every book pinned for one small set of entries."""

import io
from datetime import date, datetime, timedelta

from odoo.exceptions import UserError
from odoo.fields import Command
from odoo.tests import tagged

from .common import TrBooksCase, TrBooksDataCase

BOOK_REPORTS = {
    "journal": "complete_l10n_tr_books.report_journal_book",
    "ledger": "complete_l10n_tr_books.report_ledger_book",
    "trial": "complete_l10n_tr_books.report_trial_book",
}


def render_html(wizard):
    html, _kind = wizard.env["ir.actions.report"]._render_qweb_html(
        BOOK_REPORTS[wizard.book], wizard.ids, wizard._prepare_report_data()
    )
    return html.decode()


def render_xlsx(wizard):
    from openpyxl import load_workbook

    action = wizard.button_export_xlsx()
    content, _kind = wizard.env["ir.actions.report"]._render_xlsx(
        action["report_name"], wizard.ids, data=action["data"]
    )
    return load_workbook(io.BytesIO(content)).active


@tagged("post_install_l10n", "post_install", "-at_install")
class TestReviewGuards(TrBooksCase):
    def statement_line(self, day, amount):
        """A bank statement line: its entry is posted at once, and Community writes the
        line's date onto the entry past the read-only check of posted entries."""
        return self.env["account.bank.statement.line"].create(
            {
                "journal_id": self.company_data["default_journal_bank"].id,
                "date": day,
                "amount": amount,
                "payment_ref": "B3 transfer",
                # booked at once on its counterpart: a reconciled line, the period can lock
                "counterpart_account_id": self.sales.id,
            }
        )

    def test_b3_redate_stored_entry_refused(self):
        self.entry(date(2025, 1, 5), self.cash, self.capital, 500.0)
        line = self.statement_line(date(2025, 3, 10), 100.0)
        move = line.move_id
        self.assertEqual(move.state, "posted")
        self.assertTrue(line.is_reconciled)
        self.company.fiscalyear_lock_date = date(2025, 3, 31)
        self.assertEqual(move.tr_book_entry_no, 2)

        # Community: the date of a posted entry is read-only, and its locked period closed
        with self.assertRaises(UserError):
            move.write({"date": date(2025, 3, 20)})
        with self.assertRaises(UserError):
            line.date = date(2025, 4, 10)

        # the lock lowered after storing: Community lets the date move, the books do not
        self.company.fiscalyear_lock_date = date(2025, 1, 31)
        self.assertEqual(self.company.tr_book_stored_until, date(2025, 3, 31))
        for day in (date(2025, 3, 20), date(2025, 6, 1), date(2026, 1, 5), date(2024, 12, 1)):
            with self.subTest(day=day), self.assertRaisesRegex(UserError, "date cannot change"):
                line.date = day

        # a lock date exception lets Community through: the books refuse
        self.company.fiscalyear_lock_date = date(2025, 3, 31)
        self.env["account.lock_exception"].create(
            {
                "company_id": self.company.id,
                "user_id": self.env.user.id,
                "fiscalyear_lock_date": date(2025, 1, 1),
                "end_datetime": datetime.now() + timedelta(hours=1),
                "reason": "redate",
            }
        )
        self.env.invalidate_all()
        with self.assertRaisesRegex(UserError, "date cannot change"):
            line.date = date(2025, 4, 10)
        with self.assertRaisesRegex(UserError, "date cannot change"):
            line.date = date(2025, 3, 1)
        # read back from the database, not from the cache
        self.env.invalidate_all()
        self.assertEqual(move.date, date(2025, 3, 10))
        self.assertEqual(move.tr_book_entry_no, 2)
        self.assertEqual(self.numbers(move), [2])
        # writing the same date is no redating
        line.date = date(2025, 3, 10)
        # an entry without a stored number in the open period may still be redated this way
        open_line = self.statement_line(date(2025, 5, 10), 20.0)
        open_line.date = date(2025, 5, 20)
        self.assertEqual(open_line.move_id.date, date(2025, 5, 20))

    def test_b4_hard_lock_alone_stores_on_root(self):
        january = self.entry(date(2025, 1, 5), self.cash, self.capital, 500.0)
        march = self.entry(date(2025, 3, 10), self.cash, self.sales, 100.0)
        may = self.entry(date(2025, 5, 2), self.cash, self.sales, 70.0)
        self.assertFalse(self.company.parent_id)
        self.company.hard_lock_date = date(2025, 3, 31)
        self.assertFalse(self.company.fiscalyear_lock_date)
        self.assertEqual(self.company.tr_book_stored_until, date(2025, 3, 31))
        self.assertEqual(
            [january.tr_book_entry_no, march.tr_book_entry_no, may.tr_book_entry_no], [1, 2, 0]
        )

    def test_b7_branch_account_three_digit_code(self):
        branch = self.env["res.company"].create(
            {"name": "Branch Ankara", "parent_id": self.company.id}
        )
        self.env.user.company_ids |= branch
        account = (
            self.env["account.account"]
            .with_company(branch)
            .create(
                {
                    "code": "1209001",
                    "name": "Branch Customers",
                    "account_type": "asset_receivable",
                    "reconcile": True,
                    "company_ids": [Command.set(branch.ids)],
                }
            )
        )
        self.assertEqual(account.company_ids, branch)
        move = (
            self.env["account.move"]
            .with_company(branch)
            .create(
                {
                    "move_type": "entry",
                    "date": date(2025, 4, 1),
                    "journal_id": self.misc.id,
                    "company_id": branch.id,
                    "line_ids": [
                        Command.create({"account_id": account.id, "debit": 250.0}),
                        Command.create({"account_id": self.sales.id, "credit": 250.0}),
                    ],
                }
            )
        )
        move.action_post()
        for level in ("both", "three", "detail"):
            book = self.wizard("trial", trial_level=level)._tr_trial_data()
            codes = [row["code"] for row in book["rows"]]
            self.assertNotIn("", codes, level)
            self.assertIn("1209001" if level != "three" else "120", codes, level)
        book = self.wizard("trial", trial_level="both")._tr_trial_data()
        ledger = next(row for row in book["rows"] if row["code"] == "120")
        self.assertEqual((ledger["level"], ledger["debit"]), (0, 250.0))
        ledger_book = self.wizard("ledger", ledger_level="three")._tr_ledger_data()
        self.assertIn("120", [acc["code"] for acc in ledger_book["accounts"]])
        journal = self.wizard("journal")._tr_journal_data()
        self.assertEqual(journal["entries"][0]["lines"][0]["code"], "1209001")


@tagged("post_install_l10n", "post_install", "-at_install")
class TestReviewAmounts(TrBooksDataCase):
    """The six entries of 2025 (TrBooksDataCase), numbered by date then posting:
    1 Opening 02.01 cash/capital 10 000, 2 Deposit 20.01 bank/cash 4 000,
    3 Sale A 14.02 customers/sales 1 200, 4 Sale B 14.02 1200001/sales 800,
    5 Collection 03.03 cash/customers 700, 6 Return 03.03 sales/1200001 50."""

    def trial_expected(self):
        return {
            self.cash.code: (10700.0, 4000.0, 6700.0, 0.0),
            self.bank.code: (4000.0, 0.0, 4000.0, 0.0),
            self.customers.code: (1200.0, 700.0, 500.0, 0.0),
            "1200001": (800.0, 50.0, 750.0, 0.0),
            self.capital.code: (0.0, 10000.0, 0.0, 10000.0),
            self.sales.code: (50.0, 2000.0, 0.0, 1950.0),
        }

    # -- B5 ----------------------------------------------------------------------------------

    def test_b5_both_total_is_journal_total(self):
        journal = self.wizard("journal")._tr_journal_data()
        book = self.wizard("trial", trial_level="both")._tr_trial_data()
        totals = book["totals"]
        self.assertEqual((totals["debit"], totals["credit"]), (16750.0, 16750.0))
        self.assertEqual((journal["debit"], journal["credit"]), (16750.0, 16750.0))
        self.assertEqual((totals["debit_balance"], totals["credit_balance"]), (11950.0, 11950.0))
        # a reader adding every printed row would count each amount twice: the book says so
        printed = sum(row["debit"] for row in book["rows"])
        self.assertEqual(printed, 2 * 16750.0)
        html = render_html(self.wizard("trial", trial_level="both"))
        self.assertIn("are their subtotals", html)
        for level in ("three", "detail"):
            self.assertNotIn(
                "are their subtotals", render_html(self.wizard("trial", trial_level=level))
            )
        sheet = render_xlsx(self.wizard("trial", trial_level="both"))
        self.assertIn(
            "subtotals", " ".join(str(c.value) for row in sheet.iter_rows() for c in row if c.value)
        )

    # -- B6 ----------------------------------------------------------------------------------

    def test_b6_currency_notice(self):
        self.assertEqual(self.company.currency_id.name, "TRY")
        wizard = self.wizard("trial")
        self.assertFalse(wizard.tr_currency_notice)
        self.assertFalse(wizard._tr_trial_data()["currency_notice"])
        self.assertNotIn("not in Turkish lira", render_html(wizard))

        eur = self.env.ref("base.EUR")
        eur.active = True
        euro = self.env["res.company"].create(
            {"name": "Euro Ltd.", "currency_id": eur.id, "country_id": self.env.ref("base.tr").id}
        )
        self.env.user.company_ids |= euro
        for book in ("journal", "ledger", "trial"):
            wizard = self.wizard(book, company_id=euro.id)
            self.assertIn("EUR", wizard.tr_currency_notice)
            self.assertIn("not in Turkish lira", wizard.tr_currency_notice)
            html = render_html(wizard)
            self.assertIn("not in Turkish lira", html, book)
            sheet = render_xlsx(wizard)
            texts = " ".join(str(c.value) for row in sheet.iter_rows() for c in row if c.value)
            self.assertIn("not in Turkish lira", texts, book)
        # a notice, not a refusal: the books are made
        self.assertEqual(self.wizard("trial", company_id=euro.id)._tr_trial_data()["rows"], [])

    # -- B8 ----------------------------------------------------------------------------------

    def test_b8_trial_balance_every_column(self):
        for totals_mode in ("cumulative", "period"):
            book = self.wizard("trial", trial_level="detail", trial_totals=totals_mode)
            book = book._tr_trial_data()
            printed = {
                row["code"]: (
                    row["debit"],
                    row["credit"],
                    row["debit_balance"],
                    row["credit_balance"],
                )
                for row in book["rows"]
            }
            self.assertEqual(printed, self.trial_expected(), totals_mode)
            for row in book["rows"]:
                self.assertEqual((row["opening_debit"], row["opening_credit"]), (0.0, 0.0))
            self.assertEqual(
                {key: book["totals"][key] for key in book["totals"]},
                {
                    "opening_debit": 0.0,
                    "opening_credit": 0.0,
                    "debit": 16750.0,
                    "credit": 16750.0,
                    "debit_balance": 11950.0,
                    "credit_balance": 11950.0,
                },
            )
        # the ledger level: 120 nets its two sub-accounts
        book = self.wizard("trial", trial_level="three")._tr_trial_data()
        printed = {
            row["code"]: (row["debit"], row["credit"], row["debit_balance"], row["credit_balance"])
            for row in book["rows"]
        }
        self.assertEqual(printed["120"], (2000.0, 750.0, 1250.0, 0.0))
        self.assertEqual(len(printed), 5)

    def test_b8_ledger_running_balance(self):
        book = self.wizard("ledger")._tr_ledger_data()
        by_code = {account["code"]: account for account in book["accounts"]}

        def lines(code):
            return [
                (row["number"], row["debit"], row["credit"], row["balance"])
                for row in by_code[code]["rows"]
            ]

        # a debit account
        self.assertEqual(
            lines(self.cash.code),
            [(1, 10000.0, 0.0, 10000.0), (2, 0.0, 4000.0, 6000.0), (5, 700.0, 0.0, 6700.0)],
        )
        cash = by_code[self.cash.code]
        self.assertEqual((cash["opening"], cash["debit"], cash["credit"]), (0.0, 10700.0, 4000.0))
        # a credit account
        self.assertEqual(
            lines(self.sales.code),
            [(3, 0.0, 1200.0, -1200.0), (4, 0.0, 800.0, -2000.0), (6, 50.0, 0.0, -1950.0)],
        )
        # with the earlier year brought forward, the running balance starts from it
        book = self.wizard("ledger", opening_mode="all")._tr_ledger_data()
        cash = next(acc for acc in book["accounts"] if acc["code"] == self.cash.code)
        self.assertEqual([row["balance"] for row in cash["rows"]], [10300.0, 6300.0, 7000.0])

    def test_b8_journal_two_pages(self):
        book = self.wizard("journal", lines_per_page=12)._tr_journal_data()
        pages = book["pages"]
        self.assertEqual(len(pages), 2)
        numbers = [
            [row["entry"]["number"] for row in page["rows"] if row["kind"] == "entry"]
            for page in pages
        ]
        self.assertEqual(numbers, [[1, 2, 3], [4, 5, 6]])
        amounts = [
            (
                page["brought_debit"],
                page["brought_credit"],
                page["page_debit"],
                page["page_credit"],
                page["carried_debit"],
                page["carried_credit"],
            )
            for page in pages
        ]
        self.assertEqual(
            amounts,
            [
                (0.0, 0.0, 15200.0, 15200.0, 15200.0, 15200.0),
                (15200.0, 15200.0, 1550.0, 1550.0, 16750.0, 16750.0),
            ],
        )
        self.assertEqual(
            [entry["debit"] for entry in book["entries"]],
            [10000.0, 4000.0, 1200.0, 800.0, 700.0, 50.0],
        )

    def test_b8_spreadsheet_cells(self):
        # the trial balance: one row per account, the four amounts in columns C to F
        sheet = render_xlsx(self.wizard("trial", trial_level="detail"))
        rows = [[cell.value for cell in row] for row in sheet.iter_rows()]
        printed = {row[0]: tuple(row[2:6]) for row in rows if row[0] in self.trial_expected()}
        self.assertEqual(printed, self.trial_expected())
        total = next(row for row in rows if row[1] == "Total")
        self.assertEqual(tuple(total[2:6]), (16750.0, 16750.0, 11950.0, 11950.0))
        # the ledger: the cash lines and their running balance in columns B, F, G, H
        sheet = render_xlsx(self.wizard("ledger"))
        rows = [[cell.value for cell in row] for row in sheet.iter_rows()]
        start = next(i for i, row in enumerate(rows) if row[0] == self.cash.code)
        self.assertEqual(rows[start + 1][4:8], ["Opening balance", 0.0, 0.0, 0.0])
        self.assertEqual(
            [(row[1], row[5], row[6], row[7]) for row in rows[start + 2 : start + 5]],
            [(1, 10000.0, 0.0, 10000.0), (2, 0.0, 4000.0, 6000.0), (5, 700.0, 0.0, 6700.0)],
        )
        self.assertEqual(rows[start + 5][4:8], ["Account total", 10700.0, 4000.0, 6700.0])
        # the journal: each entry's total row, then the grand total
        sheet = render_xlsx(self.wizard("journal"))
        rows = [[cell.value for cell in row] for row in sheet.iter_rows()]
        entry_totals = [(row[0], row[6], row[7]) for row in rows if row[5] == "Entry total"]
        self.assertEqual(
            entry_totals,
            [
                (1, 10000.0, 10000.0),
                (2, 4000.0, 4000.0),
                (3, 1200.0, 1200.0),
                (4, 800.0, 800.0),
                (5, 700.0, 700.0),
                (6, 50.0, 50.0),
            ],
        )
        total = next(row for row in rows if row[5] == "Total")
        self.assertEqual((total[6], total[7]), (16750.0, 16750.0))


@tagged("post_install_l10n", "post_install", "-at_install")
class TestBroughtForwardNote(TrBooksCase):
    """Claim K1 of the Türkiye 2 review: the cumulative Mizan of 2026, 2025 not closed and its
    balances brought forward, in a currency of three decimals (the lira made so for the test)."""

    def setUp(self):
        super().setUp()
        self.company.currency_id.rounding = 0.001
        self.entry(date(2025, 1, 2), self.cash, self.capital, 10000.125, label="Capital")
        self.entry(date(2025, 6, 1), self.cash, self.sales, 1200.0, label="Sale 2025")
        self.entry(date(2026, 2, 1), self.bank, self.cash, 300.0, label="Deposit 2026")

    def mizan(self):
        return self.wizard(
            "trial", date(2026, 1, 1), date(2026, 12, 31), trial_level="detail", opening_mode="all"
        )

    def test_k1_note_own_cell_currency_decimals(self):
        wizard = self.mizan()
        self.assertEqual(round(wizard._tr_trial_data()["brought_forward"], 3), 11200.125)
        note = (
            "The totals include the balances brought forward from earlier years, which are "
            "not in the journal: 11,200.125"
        )
        sheet = render_xlsx(wizard)
        self.assertEqual(sheet["D3"].value, "Cumulative totals from 01/01/2026")
        self.assertEqual(sheet["D4"].value, note)
        self.assertEqual(sheet["A4"].value, "Fiscal Year")
        cash = next(row for row in sheet.iter_rows() if row[0].value == self.cash.code)
        self.assertEqual([cell.value for cell in cash[2:6]], [11200.125, 300.0, 10900.125, 0.0])
        self.assertIn("#,##0.000", cash[2].number_format)
        html = render_html(wizard)
        self.assertRegex(
            html, r"<span>Cumulative totals from</span>\s*<span [^>]*>01/01/2026</span>\s*</div>"
        )
        self.assertRegex(html, r"not in the journal:</span>\s*11,200\.125\s*</div>")
        self.assertIn("10,900.125", html)
        self.assertNotIn("11,200.13", html)
