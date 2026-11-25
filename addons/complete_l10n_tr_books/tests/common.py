# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""A company on the Turkish uniform chart (chart template ``tr``) and entries to book."""

from datetime import date

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.fields import Command


class TrBooksCase(AccountTestInvoicingCommon):
    @classmethod
    @AccountTestInvoicingCommon.setup_chart_template("tr")
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.company_data["company"]
        cls.misc = cls.company_data["default_journal_misc"]
        cls.cash = cls.company_data["default_journal_cash"].default_account_id
        cls.bank = cls.company_data["default_journal_bank"].default_account_id
        ref = cls.env["account.chart.template"].with_company(cls.company).ref
        cls.sales = ref("tr600")
        cls.customers = ref("tr120")
        cls.suppliers = ref("tr320")
        cls.capital = ref("tr500")

    def entry(self, day, debit_account, credit_account, amount, post=True, label=None):
        move = self.env["account.move"].create(
            {
                "move_type": "entry",
                "date": day,
                "journal_id": self.misc.id,
                "ref": label,
                "line_ids": [
                    Command.create(
                        {"account_id": debit_account.id, "debit": amount, "name": label}
                    ),
                    Command.create(
                        {"account_id": credit_account.id, "credit": amount, "name": label}
                    ),
                ],
            }
        )
        if post:
            move.action_post()
        return move

    def wizard(self, book, date_from=date(2025, 1, 1), date_to=date(2025, 12, 31), **vals):
        return self.env["complete.tr.book.wizard"].create(
            {
                "book": book,
                "company_id": self.company.id,
                "date_from": date_from,
                "date_to": date_to,
                **vals,
            }
        )

    def numbers(self, *moves):
        moves[0].invalidate_model(["tr_book_entry_number", "tr_book_entry_no"])
        return [move.tr_book_entry_number for move in moves]


class TrBooksDataCase(TrBooksCase):
    """Six entries of 2025, one on a seventh-digit sub-account, and one entry of 2024."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # a customer sub-account with a seventh digit, under the ledger account 120
        cls.customer_seven = cls.env["account.account"].create(
            {
                "code": "1200001",
                "name": "Customer Seven",
                "account_type": "asset_receivable",
                "reconcile": True,
                "company_ids": [cls.company.id],
            }
        )

    def setUp(self):
        super().setUp()
        self.moves = [
            self.entry(date(2025, 1, 2), self.cash, self.capital, 10000.0, label="Opening"),
            self.entry(date(2025, 2, 14), self.customers, self.sales, 1200.0, label="Sale A"),
            self.entry(date(2025, 1, 20), self.bank, self.cash, 4000.0, label="Deposit"),
            self.entry(date(2025, 2, 14), self.customer_seven, self.sales, 800.0, label="Sale B"),
            self.entry(date(2025, 3, 3), self.cash, self.customers, 700.0, label="Collection"),
            self.entry(date(2025, 3, 3), self.sales, self.customer_seven, 50.0, label="Return"),
        ]
        # an earlier year: outside the 2025 books unless brought forward
        self.entry(date(2024, 11, 5), self.cash, self.capital, 300.0, label="Old")
