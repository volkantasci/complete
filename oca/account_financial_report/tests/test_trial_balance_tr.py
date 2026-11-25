# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).
import re
import unittest

from odoo import fields
from odoo.fields import Command
from odoo.modules.registry import Registry
from odoo.tests import tagged
from odoo.tests.common import get_db_name

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged("post_install_l10n", "post_install", "-at_install")
class TestTrialBalanceTurkishChart(AccountTestInvoicingCommon):
    """The trial balance hierarchy on the Turkish uniform chart (l10n_tr).

    In 20.0 the chart's classes (``1``) and groups (``10``) are inactive parent
    accounts and its ledger accounts are padded to six digits (``120`` is
    ``120000``, child of ``12``). The cash and bank accounts the chart creates
    for its journals (``100001``, ``102001``) have no parent: the report places
    them under the group of their code prefix.
    """

    @classmethod
    @AccountTestInvoicingCommon.setup_chart_template("tr")
    def setUpClass(cls):
        # The class environment does not exist yet: ask the registry.
        if "l10n_tr" not in Registry(get_db_name())._init_modules:
            raise unittest.SkipTest("l10n_tr is not installed")
        super().setUpClass()
        cls.company = cls.company_data["company"]
        cls.cash = cls.company_data["default_journal_cash"].default_account_id
        cls.bank = cls.company_data["default_journal_bank"].default_account_id
        cls.income = cls.env["account.chart.template"].with_company(cls.company).ref(
            "tr600"
        )
        today = fields.Date.today()
        cls.date_from = today.replace(month=1, day=1)
        cls.date_to = today.replace(month=12, day=31)
        for debit_account, credit_account, amount in (
            (cls.cash, cls.income, 1000.0),
            (cls.bank, cls.cash, 400.0),
        ):
            move = cls.env["account.move"].create(
                {
                    "move_type": "entry",
                    "date": today,
                    "journal_id": cls.company_data["default_journal_misc"].id,
                    "line_ids": [
                        Command.create(
                            {"account_id": debit_account.id, "debit": amount}
                        ),
                        Command.create(
                            {"account_id": credit_account.id, "credit": amount}
                        ),
                    ],
                }
            )
            move.action_post()

    def _wizard(self, **vals):
        return self.env["trial.balance.report.wizard"].create(
            {
                "date_from": self.date_from,
                "date_to": self.date_to,
                "fy_start_date": self.date_from,
                "target_move": "posted",
                "hide_account_at_0": True,
                "show_hierarchy": True,
                "company_id": self.company.id,
                **vals,
            }
        )

    def _rows(self, wizard):
        data = wizard._prepare_report_data()
        res = self.env["report.account_financial_report.trial_balance"]
        return res._get_report_values(wizard, data)["trial_balance"]

    def _row(self, rows, code):
        found = [row for row in rows if row["code"] == code]
        self.assertEqual(len(found), 1, code)
        return found[0]

    def test_hierarchy_levels_and_totals(self):
        self.assertFalse(self.cash.parent_id)
        rows = self._rows(self._wizard())
        expected = {
            # code: (level, ending balance)
            "1": (0, 1000.0),
            "10": (1, 1000.0),
            # no 100 nor 102 ledger account on l10n_tr 20.0: made-up rows
            "100": (2, 600.0),
            self.cash.code: (3, 600.0),
            "102": (2, 400.0),
            self.bank.code: (3, 400.0),
            "6": (0, -1000.0),
            "60": (1, -1000.0),
            self.income.code: (2, -1000.0),
        }
        for code, (level, balance) in expected.items():
            row = self._row(rows, code)
            self.assertEqual(row["level"], level, code)
            self.assertAlmostEqual(row["ending_balance"], balance, msg=code)
        ledger_102 = self._row(rows, "102")
        self.assertEqual(ledger_102["type"], "group_type")
        self.assertEqual(ledger_102["name"], "Bank")
        self.assertEqual(ledger_102["account_ids"], self.bank.ids)
        self.assertEqual(self._row(rows, "100")["name"], "Cash")
        self.assertEqual(
            self._row(rows, self.cash.code)["complete_code"],
            f"1 / 10 / 100 / {self.cash.code}",
        )
        # 600000 is the ledger 600 itself: no made-up row above it
        self.assertFalse([row for row in rows if row["code"] == "600"])
        # class rows first, each followed by its groups and ledgers
        codes = [row["code"] for row in rows]
        self.assertLess(codes.index("1"), codes.index("10"))
        self.assertLess(codes.index("10"), codes.index("100"))
        self.assertLess(codes.index("100"), codes.index(self.cash.code))
        self.assertLess(codes.index(self.cash.code), codes.index("102"))
        self.assertLess(codes.index("102"), codes.index(self.bank.code))
        self.assertLess(codes.index(self.bank.code), codes.index("6"))

    def _html(self, wizard):
        data = wizard._prepare_report_data()
        html, _format = self.env["ir.actions.report"]._render_qweb_html(
            "account_financial_report.trial_balance", wizard.ids, data
        )
        return html.decode()

    def _codes_shown(self, html):
        """The account codes of the rows, in their order."""
        return re.findall(r'view-type="form"[^>]*>\s*([0-9]+)\s*<', html)

    def test_level_limit(self):
        html = self._html(
            self._wizard(limit_hierarchy_level=True, show_hierarchy_level=2)
        )
        self.assertIn("Liquid Assets", html)
        shown = set(self._codes_shown(html))
        self.assertLessEqual({"1", "10", "6", "60"}, shown)
        self.assertFalse({"100", "102", self.cash.code, self.bank.code} & shown)
        # the three-digit level: ledgers, among them the made-up 100 and 102
        html = self._html(
            self._wizard(limit_hierarchy_level=True, show_hierarchy_level=3)
        )
        shown = set(self._codes_shown(html))
        self.assertLessEqual({"1", "10", "100", "102", "6", "60"}, shown)
        self.assertIn(self.income.code, shown)
        self.assertFalse({self.cash.code, self.bank.code} & shown)
        # one level further: the bank and cash accounts below their ledgers
        html = self._html(
            self._wizard(limit_hierarchy_level=True, show_hierarchy_level=4)
        )
        codes = self._codes_shown(html)
        self.assertLessEqual({"100", "102", self.cash.code, self.bank.code}, set(codes))
        self.assertEqual(
            codes[codes.index("102") + 1], self.bank.code
        )


@tagged("post_install", "-at_install")
class TestTrialBalanceParentsOtherChart(AccountTestInvoicingCommon):
    """A chart with parent accounts that is not the Turkish uniform chart
    (here the generic chart with a hand-built group ``10`` holding the 4-digit
    account ``1001``, as l10n_cn has) gets no made-up ledger row ``100``."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.company_data["company"]
        cls.group = cls.env["account.account"].create(
            {"code": "10", "name": "Group 10", "account_type": "asset_current"}
        )
        cls.account = cls.env["account.account"].create(
            {
                "code": "1001",
                "name": "Account 1001",
                "account_type": "asset_current",
                "parent_id": cls.group.id,
            }
        )
        today = fields.Date.today()
        cls.date_from = today.replace(month=1, day=1)
        cls.date_to = today.replace(month=12, day=31)
        move = cls.env["account.move"].create(
            {
                "move_type": "entry",
                "date": today,
                "journal_id": cls.company_data["default_journal_misc"].id,
                "line_ids": [
                    Command.create({"account_id": cls.account.id, "debit": 250.0}),
                    Command.create(
                        {
                            "account_id": cls.company_data[
                                "default_account_revenue"
                            ].id,
                            "credit": 250.0,
                        }
                    ),
                ],
            }
        )
        move.action_post()

    def test_no_made_up_ledger_row(self):
        wizard = self.env["trial.balance.report.wizard"].create(
            {
                "date_from": self.date_from,
                "date_to": self.date_to,
                "fy_start_date": self.date_from,
                "target_move": "posted",
                "hide_account_at_0": True,
                "show_hierarchy": True,
                "company_id": self.company.id,
            }
        )
        data = wizard._prepare_report_data()
        rows = self.env[
            "report.account_financial_report.trial_balance"
        ]._get_report_values(wizard, data)["trial_balance"]
        self.assertFalse([row for row in rows if row["code"] == "100"])
        account_row = [row for row in rows if row["code"] == "1001"][0]
        self.assertEqual(account_row["level"], 1)
        self.assertEqual(account_row["complete_code"], "10 / 1001")
        group_row = [row for row in rows if row["code"] == "10"][0]
        self.assertAlmostEqual(group_row["ending_balance"], 250.0)
