# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""The three books: their totals agree, the ledger refers to the journal, they render."""

import io
from datetime import date

from odoo.exceptions import AccessError, UserError
from odoo.fields import Command
from odoo.tests import tagged

from .common import TrBooksDataCase


@tagged("post_install_l10n", "post_install", "-at_install")
class TestBooks(TrBooksDataCase):
    def journal(self, **vals):
        return self.wizard("journal", **vals)._tr_journal_data()

    def test_journal_order_and_totals(self):
        book = self.journal()
        self.assertEqual([entry["number"] for entry in book["entries"]], [1, 2, 3, 4, 5, 6])
        dates = [entry["date"] for entry in book["entries"]]
        self.assertEqual(dates, sorted(dates))
        labels = [entry["ref"] for entry in book["entries"]]
        # same date: in the order of posting
        self.assertEqual(labels[2:4], ["Sale A", "Sale B"])
        self.assertAlmostEqual(book["debit"], book["credit"])
        self.assertAlmostEqual(book["debit"], 16750.0)
        for entry in book["entries"]:
            self.assertAlmostEqual(entry["debit"], entry["credit"])
            # the debit lines come before the credit lines
            self.assertGreater(entry["lines"][0]["debit"], 0)

    def test_journal_pages_carry_totals(self):
        book = self.journal(lines_per_page=5)
        pages = book["pages"]
        self.assertGreater(len(pages), 3)
        for previous, page in zip(pages, pages[1:], strict=False):
            self.assertAlmostEqual(page["brought_debit"], previous["carried_debit"])
            self.assertAlmostEqual(page["brought_credit"], previous["carried_credit"])
            self.assertLessEqual(len(page["rows"]), 5)
        self.assertTrue(pages[-1].get("last"))
        self.assertAlmostEqual(pages[-1]["carried_debit"], book["debit"])
        self.assertAlmostEqual(pages[-1]["carried_credit"], book["credit"])

    def test_ledger_lines_carry_journal_numbers(self):
        numbers = {entry["move_id"]: entry["number"] for entry in self.journal()["entries"]}
        book = self.wizard("ledger")._tr_ledger_data()
        rows = [row for account in book["accounts"] for row in account["rows"]]
        self.assertEqual(len(rows), 12)
        for row in rows:
            self.assertTrue(row["number"])
            self.assertEqual(row["number"], numbers[row["move_id"]])
        self.assertAlmostEqual(book["debit"], 16750.0)
        self.assertAlmostEqual(book["credit"], 16750.0)

    def test_ledger_three_digit_level(self):
        book = self.wizard("ledger", ledger_level="three")._tr_ledger_data()
        by_code = {account["code"]: account for account in book["accounts"]}
        receivables = by_code["120"]
        self.assertEqual(
            {row["code"] for row in receivables["rows"]}, {self.customers.code, "1200001"}
        )
        self.assertAlmostEqual(receivables["balance"], 1200.0 - 700.0 + 800.0 - 50.0)

    def test_trial_balance_agrees_with_journal(self):
        journal = self.journal()
        for level in ("both", "three", "detail"):
            book = self.wizard("trial", trial_level=level)._tr_trial_data()
            totals = book["totals"]
            self.assertAlmostEqual(totals["debit"], journal["debit"], msg=level)
            self.assertAlmostEqual(totals["credit"], journal["credit"], msg=level)
            self.assertAlmostEqual(totals["debit_balance"], totals["credit_balance"], msg=level)
            self.assertFalse(book["with_opening"])

    def test_trial_balance_three_digit_groups_seventh_digit(self):
        book = self.wizard("trial", trial_level="both")._tr_trial_data()
        codes = [row["code"] for row in book["rows"]]
        ledger = book["rows"][codes.index("120")]
        self.assertEqual(ledger["level"], 0)
        self.assertEqual(ledger["name"], self.customers.name)
        self.assertAlmostEqual(ledger["debit"], 1200.0 + 800.0)
        self.assertAlmostEqual(ledger["credit"], 700.0 + 50.0)
        self.assertAlmostEqual(ledger["debit_balance"], 1250.0)
        # the sub-accounts follow their ledger account
        index = codes.index("120")
        self.assertEqual(codes[index + 1 : index + 3], [self.customers.code, "1200001"])
        # the journals' cash and bank accounts have no ledger account: the chart's names
        self.assertIn("100", codes)
        self.assertEqual(book["rows"][codes.index("102")]["name"], "Banks")
        three = self.wizard("trial", trial_level="three")._tr_trial_data()
        self.assertTrue(all(len(row["code"]) == 3 for row in three["rows"]))

    def test_opening_balances(self):
        # within the year: the entries before the start date
        book = self.wizard(
            "trial", date_from=date(2025, 2, 1), trial_totals="period"
        )._tr_trial_data()
        self.assertTrue(book["with_opening"])
        totals = book["totals"]
        self.assertAlmostEqual(totals["opening_debit"], totals["opening_credit"])
        self.assertAlmostEqual(totals["opening_debit"], 10000.0)
        self.assertAlmostEqual(totals["debit_balance"], totals["credit_balance"])
        # all earlier entries: the 2024 entry is brought forward
        book = self.wizard("trial", opening_mode="all", trial_totals="period")._tr_trial_data()
        cash = next(row for row in book["rows"] if row["code"] == self.cash.code)
        self.assertAlmostEqual(cash["opening_debit"], 300.0)
        self.assertAlmostEqual(book["totals"]["debit_balance"], book["totals"]["credit_balance"])
        ledger = self.wizard("ledger", opening_mode="all")._tr_ledger_data()
        cash = next(acc for acc in ledger["accounts"] if acc["code"] == self.cash.code)
        self.assertAlmostEqual(cash["opening"], 300.0)

    def test_trial_balance_cumulative(self):
        """By default the totals run from the first day of the fiscal year (Turkish practice),
        whatever the start date; earlier balances brought forward count like an opening entry.
        """
        book = self.wizard(
            "trial", date_from=date(2025, 2, 1), date_to=date(2025, 2, 28)
        )._tr_trial_data()
        self.assertTrue(book["cumulative"])
        self.assertFalse(book["with_opening"])
        self.assertEqual(book["totals_from"], date(2025, 1, 1))
        self.assertAlmostEqual(book["totals"]["debit"], 10000.0 + 4000.0 + 1200.0 + 800.0)
        self.assertAlmostEqual(book["totals"]["debit"], book["totals"]["credit"])
        book = self.wizard("trial", opening_mode="all")._tr_trial_data()
        cash = next(row for row in book["rows"] if row["code"] == self.cash.code)
        self.assertAlmostEqual(cash["debit"], 10000.0 + 700.0 + 300.0)
        self.assertAlmostEqual(book["totals"]["debit"], 16750.0 + 300.0)
        self.assertAlmostEqual(book["totals"]["debit"], book["totals"]["credit"])
        self.assertAlmostEqual(book["totals"]["debit_balance"], book["totals"]["credit_balance"])

    def test_earlier_profit_and_loss_on_unaffected_earnings(self):
        self.entry(date(2024, 12, 1), self.cash, self.sales, 500.0, label="Old sale")
        unaffected = self.company.get_unaffected_earnings_account()
        book = self.wizard("trial", opening_mode="all", trial_totals="period")._tr_trial_data()
        row = next(row for row in book["rows"] if row["code"] == unaffected.code)
        self.assertAlmostEqual(row["opening_credit"], 500.0)
        self.assertNotIn("", [row["code"] for row in book["rows"]])

    def test_earlier_profit_and_loss_without_unaffected_earnings_account(self):
        """No account to carry the result: a clear error, never a row without an account."""
        self.entry(date(2024, 12, 1), self.cash, self.sales, 500.0, label="Old sale")
        self.company.get_unaffected_earnings_account().account_type = "equity"
        with self.assertRaisesRegex(UserError, "Current Year Earnings"):
            self.wizard("trial", opening_mode="all")._tr_trial_data()
        # without earlier entries to carry, or with the fiscal year only, the books are made
        self.wizard("trial")._tr_trial_data()

    def test_hide_empty_off_lists_every_account(self):
        expense = self.env["account.chart.template"].with_company(self.company).ref("tr770")
        shown = self.wizard("trial", hide_empty=False, trial_level="detail")._tr_trial_data()
        row = next(row for row in shown["rows"] if row["code"] == expense.code)
        self.assertEqual((row["debit"], row["credit"]), (0.0, 0.0))
        hidden = self.wizard("trial", trial_level="detail")._tr_trial_data()
        self.assertNotIn(expense.code, [row["code"] for row in hidden["rows"]])
        self.assertAlmostEqual(shown["totals"]["debit"], hidden["totals"]["debit"])
        ledger = self.wizard("ledger", hide_empty=False)._tr_ledger_data()
        self.assertIn(expense.code, [account["code"] for account in ledger["accounts"]])

    def test_long_entry_goes_on_with_its_heading(self):
        lines = [(self.cash, 10.0, 0.0)] * 6 + [(self.sales, 0.0, 60.0)]
        long_move = self.env["account.move"].create(
            {
                "move_type": "entry",
                "date": date(2025, 3, 20),
                "journal_id": self.misc.id,
                "line_ids": [
                    Command.create({"account_id": acc.id, "debit": debit, "credit": credit})
                    for acc, debit, credit in lines
                ],
            }
        )
        long_move.action_post()
        pages = self.journal(lines_per_page=6)["pages"]
        for page in pages:
            self.assertEqual(page["rows"][0]["kind"], "entry", "a page starts with a heading")
            self.assertLessEqual(len(page["rows"]), 6)
            self.assertNotEqual(page["rows"][-1]["kind"], "entry", "no heading alone at the foot")
        continued = [page["rows"][0] for page in pages if page["rows"][0].get("continued")]
        self.assertTrue(continued)
        self.assertEqual({row["entry"]["move_id"] for row in continued}, {long_move.id})
        # a short entry is never split: every page but the long entry's holds whole entries
        for page in pages:
            entry_ids = {row["entry"]["move_id"] for row in page["rows"]}
            if long_move.id not in entry_ids:
                kinds = [row["kind"] for row in page["rows"]]
                self.assertEqual(kinds.count("entry"), kinds.count("total"))

    def render_html(self, wizard):
        data = wizard._prepare_report_data()
        report = self.env["ir.actions.report"]
        html, _kind = report._render_qweb_html(
            {
                "journal": "complete_l10n_tr_books.report_journal_book",
                "ledger": "complete_l10n_tr_books.report_ledger_book",
                "trial": "complete_l10n_tr_books.report_trial_book",
            }[wizard.book],
            wizard.ids,
            data,
        )
        return html.decode()

    def test_html_render(self):
        html = self.render_html(self.wizard("journal", lines_per_page=6))
        self.assertIn("Brought Forward", html)
        self.assertIn("Carried Forward", html)
        self.assertIn("Grand Total", html)
        self.assertIn("Sale B", html)
        html = self.render_html(self.wizard("ledger"))
        self.assertIn("1200001", html)
        self.assertIn('class="o_tr_entry_no">6<', html)
        html = self.render_html(self.wizard("trial"))
        self.assertIn("Debit Balance", html)
        self.assertIn("Customer Seven", html)

    def test_access(self):
        """Who sees Invoicing > Reporting may make the books; other users may not."""
        users = self.env["res.users"].with_context(no_reset_password=True)
        billing = users.create(
            {
                "name": "Billing",
                "login": "tr_books_billing",
                "company_id": self.company.id,
                "company_ids": [self.company.id],
                "group_ids": [self.env.ref("account.group_account_invoice").id],
            }
        )
        wizard = self.wizard("trial").with_user(billing)
        self.assertAlmostEqual(wizard._tr_trial_data()["totals"]["debit"], 16750.0)
        employee = users.create(
            {
                "name": "Employee",
                "login": "tr_books_employee",
                "company_id": self.company.id,
                "company_ids": [self.company.id],
                "group_ids": [self.env.ref("base.group_user").id],
            }
        )
        with self.assertRaises(AccessError):
            self.env["complete.tr.book.wizard"].with_user(employee).create({"book": "journal"})
        # a user of another company only cannot make this company's books
        other = self.env["res.company"].create({"name": "Other Company"})
        outsider = users.create(
            {
                "name": "Outsider",
                "login": "tr_books_outsider",
                "company_id": other.id,
                "company_ids": [other.id],
                "group_ids": [self.env.ref("account.group_account_invoice").id],
            }
        )
        with self.assertRaises(AccessError):
            self.env["complete.tr.book.wizard"].with_user(outsider).create(
                {
                    "book": "trial",
                    "company_id": self.company.id,
                    "date_from": date(2025, 1, 1),
                    "date_to": date(2025, 12, 31),
                }
            )._tr_trial_data()
        # a user of the root company without one of its branches neither
        branch = self.env["res.company"].create({"name": "Branch", "parent_id": self.company.id})
        with self.assertRaisesRegex(AccessError, "all its branches"):
            self.wizard("trial").with_user(billing)._tr_trial_data()
        self.assertTrue(branch)

    def test_turkish_terms(self):
        """The books read in the regulation's Turkish words."""
        self.env["res.lang"]._activate_lang("tr_TR")
        self.env["ir.module.module"]._load_module_terms(
            ["complete_l10n_tr_books", "account"], ["tr_TR"], overwrite=True
        )
        html = self.render_html(self.wizard("trial").with_context(lang="tr_TR"))
        for word in ("Mizan", "Borç Bakiye", "Alacak Bakiye", "Hesap Kodu"):
            self.assertIn(word, html)
        html = self.render_html(self.wizard("journal", lines_per_page=6).with_context(lang="tr_TR"))
        for word in ("Yevmiye Defteri", "Madde No", "Nakli Yekün", "Borç", "Alacak"):
            self.assertIn(word, html)
        html = self.render_html(self.wizard("ledger").with_context(lang="tr_TR"))
        self.assertIn("Defter-i Kebir", html)

    def test_xlsx_render(self):
        from openpyxl import load_workbook

        report = self.env["ir.actions.report"]
        for book, total_col in (("journal", 7), ("ledger", 6), ("trial", 3)):
            wizard = self.wizard(book)
            action = wizard.button_export_xlsx()
            self.assertEqual(action["report_type"], "xlsx")
            content, kind = report._render_xlsx(
                action["report_name"], wizard.ids, data=action["data"]
            )
            self.assertEqual(kind, "xlsx")
            sheet = load_workbook(io.BytesIO(content)).active
            last = [cell.value for cell in sheet[sheet.max_row]]
            self.assertIn("Total", last, book)
            self.assertAlmostEqual(last[total_col - 1], 16750.0, msg=book)
