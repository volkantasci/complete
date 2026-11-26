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
        # a second company on the same chart: its accounts are no rows here
        cls.company_data_2 = cls.setup_other_company()
        cls.cash = cls.company_data["default_journal_cash"].default_account_id
        cls.bank = cls.company_data["default_journal_bank"].default_account_id
        chart = cls.env["account.chart.template"].with_company(cls.company)
        # 601000 is the ledger 601 padded to six digits, alone under group 60
        # (not 600000: the test setup copies it, and the copies sit beside it)
        cls.income = chart.ref("tr601")
        # 702000 "Basic Salary" has the padded code of the ledger 702, but
        # 702100-702500 sit beside it directly under group 70: it is one of
        # the ledger's accounts, not the ledger
        cls.salary = chart.ref("tr702000")
        cls.transport = chart.ref("tr702100")
        cls.transitory = chart.ref("tr700")
        cls.payable = chart.ref("tr320100")
        today = fields.Date.today()
        cls.date_from = today.replace(month=1, day=1)
        cls.date_to = today.replace(month=12, day=31)
        for debit_account, credit_account, amount in (
            (cls.cash, cls.income, 1000.0),
            (cls.bank, cls.cash, 400.0),
            (cls.salary, cls.payable, 300.0),
            (cls.transport, cls.transitory, 200.0),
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
        # both companies active, the report's first, as a user of both has
        res = self.env["report.account_financial_report.trial_balance"].with_context(
            allowed_company_ids=(self.company | self.company_data_2["company"]).ids
        )
        return res._get_report_values(wizard, data)["trial_balance"]

    def _account(self, code, companies=None, **vals):
        companies = companies or self.company
        return (
            self.env["account.account"]
            .with_company(companies[0])
            .create(
                {
                    "code": code,
                    "name": f"Account {code}",
                    "account_type": "liability_current",
                    "company_ids": [Command.set(companies.ids)],
                    **vals,
                }
            )
        )

    def _post(self, debit_account, credit_account, amount):
        move = self.env["account.move"].create(
            {
                "move_type": "entry",
                "date": fields.Date.today(),
                "journal_id": self.company_data["default_journal_misc"].id,
                "line_ids": [
                    Command.create({"account_id": debit_account.id, "debit": amount}),
                    Command.create(
                        {"account_id": credit_account.id, "credit": amount}
                    ),
                ],
            }
        )
        move.action_post()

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
        # 601000 is the ledger 601 itself: no made-up row above it
        self.assertFalse([row for row in rows if row["code"] == "601"])
        # class rows first, each followed by its groups and ledgers
        codes = [row["code"] for row in rows]
        self.assertLess(codes.index("1"), codes.index("10"))
        self.assertLess(codes.index("10"), codes.index("100"))
        self.assertLess(codes.index("100"), codes.index(self.cash.code))
        self.assertLess(codes.index(self.cash.code), codes.index("102"))
        self.assertLess(codes.index("102"), codes.index(self.bank.code))
        self.assertLess(codes.index(self.bank.code), codes.index("6"))

    def test_ledger_702_with_its_accounts(self):
        """702000 to 702500 get one ledger row 702 at the three-digit level;
        a padded ledger without siblings (700000 in the same group) is the
        ledger itself."""
        self.assertEqual(self.salary.code, "702000")
        rows = self._rows(self._wizard())
        expected = {
            "7": (0, 300.0),
            "70": (1, 300.0),
            "700000": (2, -200.0),
            "702": (2, 500.0),
            "702000": (3, 300.0),
            "702100": (3, 200.0),
            # 320000 is a parent account: the ledger 320, whatever its children
            "320000": (2, -300.0),
            "320100": (3, -300.0),
        }
        for code, (level, balance) in expected.items():
            row = self._row(rows, code)
            self.assertEqual(row["level"], level, code)
            self.assertAlmostEqual(row["ending_balance"], balance, msg=code)
        ledger = self._row(rows, "702")
        self.assertEqual(ledger["type"], "group_type")
        self.assertEqual(
            sorted(ledger["account_ids"]), sorted((self.salary | self.transport).ids)
        )
        self.assertEqual(
            self._row(rows, "702000")["complete_code"], "7 / 70 / 702 / 702000"
        )
        self.assertFalse([row for row in rows if row["code"] in ("320", "700")])
        codes = [row["code"] for row in rows]
        self.assertLess(codes.index("70"), codes.index("700000"))
        self.assertLess(codes.index("700000"), codes.index("702"))
        self.assertLess(codes.index("702"), codes.index("702000"))
        self.assertLess(codes.index("702000"), codes.index("702100"))
        # three digits: the ledger row, not its accounts; four: both
        html = self._html(
            self._wizard(limit_hierarchy_level=True, show_hierarchy_level=3)
        )
        shown = set(self._codes_shown(html))
        self.assertLessEqual({"700000", "702"}, shown)
        self.assertFalse({"702000", "702100"} & shown)
        html = self._html(
            self._wizard(limit_hierarchy_level=True, show_hierarchy_level=4)
        )
        shown = set(self._codes_shown(html))
        self.assertLessEqual({"702", "702000", "702100"}, shown)

    def test_ledger_copied_keeps_its_name(self):
        """A copy beside 600000 makes it one of the ledger 600's accounts: the
        made-up row 600 takes 600000's name; the totals do not change."""
        domestic = self.env["account.chart.template"].with_company(self.company).ref(
            "tr600"
        )
        domestic.copy()
        move = self.env["account.move"].create(
            {
                "move_type": "entry",
                "date": fields.Date.today(),
                "journal_id": self.company_data["default_journal_misc"].id,
                "line_ids": [
                    Command.create({"account_id": self.income.id, "debit": 300.0}),
                    Command.create({"account_id": domestic.id, "credit": 300.0}),
                ],
            }
        )
        move.action_post()
        rows = self._rows(self._wizard())
        expected = {
            "6": (0, -1000.0),
            "60": (1, -1000.0),
            "600": (2, -300.0),
            "600000": (3, -300.0),
            self.income.code: (2, -700.0),
        }
        for code, (level, balance) in expected.items():
            row = self._row(rows, code)
            self.assertEqual(row["level"], level, code)
            self.assertAlmostEqual(row["ending_balance"], balance, msg=code)
        self.assertEqual(self._row(rows, "600")["name"], domestic.name)
        self.assertEqual(self._row(rows, "600")["account_ids"], domestic.ids)
        self.assertEqual(
            self._row(rows, "600000")["complete_code"], "6 / 60 / 600 / 600000"
        )
        # 702000 is an account the chart defines, not the ledger: no name
        self.assertEqual(self._row(rows, "702")["name"], "")

    # A row without a parent is a root only when it holds other rows of the
    # report: then its subtotal stays whole below it. A child that is no row
    # of the report (another company's, archived, or without amounts when
    # those are hidden) leaves it in the group of its code, so that the
    # group's subtotal holds it, as it holds every row shown under it.

    def test_parentless_with_child_of_other_company(self):
        company_2 = self.company_data_2["company"]
        shared = self._account("320900", companies=self.company | company_2)
        shared.with_company(company_2).code = "320910"
        self._account("320911", companies=company_2, parent_id=shared.id)
        self._post(self.income, shared, 50.0)
        rows = self._rows(self._wizard())
        row = self._row(rows, "320900")
        self.assertEqual(row["complete_code"], "3 / 32 / 320900")
        self.assertEqual(row["level"], 2)
        self.assertAlmostEqual(self._row(rows, "32")["ending_balance"], -350.0)
        self.assertAlmostEqual(self._row(rows, "3")["ending_balance"], -350.0)
        self.assertFalse([row for row in rows if row["code"] == "320911"])

    def test_parentless_with_archived_child(self):
        head = self._account("320800")
        self._account("320801", parent_id=head.id, active=False)
        self._post(self.income, head, 50.0)
        rows = self._rows(self._wizard())
        self.assertEqual(self._row(rows, "320800")["complete_code"], "3 / 32 / 320800")
        self.assertAlmostEqual(self._row(rows, "32")["ending_balance"], -350.0)

    def test_parentless_with_child_without_amounts(self):
        """Hidden at zero, the child is no row: the account sits in its
        group. Shown at zero, the child is a row: the account is its root."""
        head = self._account("320700")
        self._account("320701", parent_id=head.id)
        self._post(self.income, head, 50.0)
        rows = self._rows(self._wizard())
        self.assertEqual(self._row(rows, "320700")["complete_code"], "3 / 32 / 320700")
        self.assertAlmostEqual(self._row(rows, "32")["ending_balance"], -350.0)
        rows = self._rows(self._wizard(hide_account_at_0=False))
        head_row = self._row(rows, "320700")
        self.assertEqual(head_row["complete_code"], "320700")
        self.assertEqual(head_row["level"], 0)
        self.assertAlmostEqual(head_row["ending_balance"], -50.0)
        self.assertEqual(
            self._row(rows, "320701")["complete_code"], "320700 / 320701"
        )
        self.assertAlmostEqual(self._row(rows, "32")["ending_balance"], -300.0)

    def test_prefix_parent_with_child_of_other_company(self):
        """3209 is a parent only in the other company: 320950 without a
        parent stays in group 32, not under 3209."""
        company_2 = self.company_data_2["company"]
        shared = self._account("3209", companies=self.company | company_2)
        shared.with_company(company_2).code = "3219"
        self._account("321901", companies=company_2, parent_id=shared.id)
        orphan = self._account("320950")
        self._post(self.income, orphan, 50.0)
        rows = self._rows(self._wizard())
        self.assertEqual(self._row(rows, "320950")["complete_code"], "3 / 32 / 320950")
        self.assertFalse([row for row in rows if row["code"] == "3209"])
        self.assertAlmostEqual(self._row(rows, "32")["ending_balance"], -350.0)

    def test_ledger_row_with_child_of_other_company(self):
        """702000 shared with the other company, with a child there: still
        one of the ledger 702's accounts here, under the made-up row 702."""
        company_2 = self.company_data_2["company"]
        self.salary.with_company(company_2).code = "702990"
        self.salary.company_ids = [Command.link(company_2.id)]
        self._account(
            "702991",
            companies=company_2,
            parent_id=self.salary.id,
            account_type="expense",
        )
        rows = self._rows(self._wizard())
        ledger = self._row(rows, "702")
        self.assertEqual(ledger["level"], 2)
        self.assertEqual(
            sorted(ledger["account_ids"]), sorted((self.salary | self.transport).ids)
        )
        self.assertEqual(
            self._row(rows, "702000")["complete_code"], "7 / 70 / 702 / 702000"
        )

    def test_parentless_account_beside_padded_ledger(self):
        """An account of the prefix without a parent (601500) sits in group
        60 beside 601000, so 601000 is one of the ledger 601's accounts: both
        go under a made-up row 601 named after 601000, rather than a ledger
        and one of its accounts side by side."""
        extra = self._account("601500", account_type="income")
        self._post(self.cash, extra, 100.0)
        rows = self._rows(self._wizard())
        ledger = self._row(rows, "601")
        self.assertEqual(ledger["level"], 2)
        self.assertEqual(ledger["name"], self.income.name)
        self.assertEqual(sorted(ledger["account_ids"]), sorted((self.income | extra).ids))
        self.assertAlmostEqual(ledger["ending_balance"], -1100.0)
        self.assertEqual(
            self._row(rows, "601000")["complete_code"], "6 / 60 / 601 / 601000"
        )
        self.assertEqual(
            self._row(rows, "601500")["complete_code"], "6 / 60 / 601 / 601500"
        )

    def test_ledger_name_from_the_chart_codes(self):
        """The made-up row's label follows the codes of the chart template,
        not XML ids."""
        # the chart's ledger 600 (padded 600000), here without an XML id
        domestic = self.env["account.chart.template"].with_company(self.company).ref(
            "tr600"
        )
        self.env["ir.model.data"].search(
            [("model", "=", "account.account"), ("res_id", "=", domestic.id)]
        ).unlink()
        self._post(self.cash, domestic, 300.0)
        rows = self._rows(self._wizard())
        self.assertEqual(self._row(rows, "600")["name"], domestic.name)
        # 702000, which the chart defines under its full code, keeps no name
        # under another XML id
        self.env["ir.model.data"].search(
            [("model", "=", "account.account"), ("res_id", "=", self.salary.id)]
        ).name = f"{self.company.id}_tr702_basic_salary"
        # a user's 100000 (no XML id) beside 100001 is not the chart's ledger
        till = self._account("100000", account_type="asset_cash", name="Till")
        self._post(till, self.income, 70.0)
        rows = self._rows(self._wizard())
        self.assertEqual(self._row(rows, "702")["name"], "")
        ledger_100 = self._row(rows, "100")
        self.assertEqual(ledger_100["name"], "Cash")
        self.assertEqual(sorted(ledger_100["account_ids"]), sorted((self.cash | till).ids))

    def test_ledger_600_alone_then_copied(self):
        """600000 alone under group 60 is the ledger 600: no made-up row; a
        copy beside it makes the row 600, named after 600000."""
        chart = self.env["account.chart.template"].with_company(self.company)
        domestic = chart.ref("tr600")
        Account = self.env["account.account"].with_context(active_test=False)
        # the test setup's copies (600000.1, 600001; fiscal positions map
        # them, so they cannot be deleted) leave the prefix 600
        copies = Account.with_company(self.company).search(
            [
                ("company_ids", "in", self.company.ids),
                ("code", "=like", "600%"),
                ("id", "!=", domestic.id),
            ]
        )
        for number, copy in enumerate(copies, start=1):
            copy.code = f"6499{number:02d}"
        self._post(self.cash, domestic, 300.0)
        rows = self._rows(self._wizard())
        self.assertFalse([row for row in rows if row["code"] == "600"])
        row = self._row(rows, "600000")
        self.assertEqual(row["level"], 2)
        self.assertEqual(row["complete_code"], "6 / 60 / 600000")
        self.assertAlmostEqual(self._row(rows, "60")["ending_balance"], -1300.0)
        domestic.copy()
        rows = self._rows(self._wizard())
        ledger = self._row(rows, "600")
        self.assertEqual(ledger["name"], domestic.name)
        self.assertEqual(ledger["account_ids"], domestic.ids)
        self.assertEqual(
            self._row(rows, "600000")["complete_code"], "6 / 60 / 600 / 600000"
        )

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


@tagged("post_install", "-at_install")
class TestTrialBalancePrefixPlacementOtherChart(AccountTestInvoicingCommon):
    """On any chart (here the generic one), an account without a parent is
    shown under the parent account whose code is its longest prefix of two
    characters or more, as 19.0 put it in the account group of its code
    prefix. A bare one-character class does not take it."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.company_data["company"]
        Account = cls.env["account.account"]
        vals = {"account_type": "asset_current"}
        cls.cls7 = Account.create({**vals, "code": "7", "name": "Class 7"})
        cls.group77 = Account.create(
            {**vals, "code": "77", "name": "Group 77", "parent_id": cls.cls7.id}
        )
        cls.child = Account.create(
            {**vals, "code": "7701", "name": "Child", "parent_id": cls.group77.id}
        )
        # no parent: under 77 by its code; 7800 has only the class 7 as prefix
        cls.orphan = Account.create({**vals, "code": "7702", "name": "Orphan"})
        cls.loose = Account.create({**vals, "code": "7800", "name": "Loose"})
        today = fields.Date.today()
        cls.date_from = today.replace(month=1, day=1)
        cls.date_to = today.replace(month=12, day=31)
        move = cls.env["account.move"].create(
            {
                "move_type": "entry",
                "date": today,
                "journal_id": cls.company_data["default_journal_misc"].id,
                "line_ids": [
                    Command.create({"account_id": cls.child.id, "debit": 100.0}),
                    Command.create({"account_id": cls.orphan.id, "debit": 40.0}),
                    Command.create({"account_id": cls.loose.id, "debit": 5.0}),
                    Command.create(
                        {
                            "account_id": cls.company_data[
                                "default_account_revenue"
                            ].id,
                            "credit": 145.0,
                        }
                    ),
                ],
            }
        )
        move.action_post()

    def test_parentless_account_under_its_prefix_parent(self):
        self.assertNotEqual(self.company.chart_template, "tr")
        self.assertFalse(self.orphan.parent_id)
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
        by_code = {row["code"]: row for row in rows}
        self.assertEqual(by_code["7702"]["complete_code"], "7 / 77 / 7702")
        self.assertEqual(by_code["7702"]["level"], 2)
        self.assertAlmostEqual(by_code["77"]["ending_balance"], 140.0)
        self.assertAlmostEqual(by_code["7"]["ending_balance"], 140.0)
        self.assertEqual(by_code["7800"]["complete_code"], "7800")
        self.assertEqual(by_code["7800"]["level"], 0)
        # no made-up ledger rows outside the Turkish chart
        self.assertFalse({"770", "780"} & set(by_code))

    def test_parentless_parent_stays_root(self):
        """An account without a parent that has children of its own (7710)
        stays a root with its children below it: group 77 holds only what
        is shown under it."""
        Account = self.env["account.account"]
        vals = {"account_type": "asset_current"}
        head = Account.create({**vals, "code": "7710", "name": "Head"})
        sub = Account.create(
            {**vals, "code": "771001", "name": "Sub", "parent_id": head.id}
        )
        move = self.env["account.move"].create(
            {
                "move_type": "entry",
                "date": fields.Date.today(),
                "journal_id": self.company_data["default_journal_misc"].id,
                "line_ids": [
                    Command.create({"account_id": head.id, "debit": 10.0}),
                    Command.create({"account_id": sub.id, "debit": 20.0}),
                    Command.create(
                        {
                            "account_id": self.company_data[
                                "default_account_revenue"
                            ].id,
                            "credit": 30.0,
                        }
                    ),
                ],
            }
        )
        move.action_post()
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
        by_code = {row["code"]: row for row in rows}
        self.assertEqual(by_code["7710"]["level"], 0)
        self.assertEqual(by_code["7710"]["complete_code"], "7710")
        self.assertAlmostEqual(by_code["7710"]["ending_balance"], 30.0)
        self.assertEqual(by_code["771001"]["complete_code"], "7710 / 771001")
        self.assertEqual(by_code["771001"]["level"], 1)
        # 77 and 7 keep 7701 and 7702 only
        self.assertAlmostEqual(by_code["77"]["ending_balance"], 140.0)
        self.assertAlmostEqual(by_code["7"]["ending_balance"], 140.0)
