# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""The detailed balance sheet and income statement on a company with the Turkish chart.

The books (Turkish lira, fiscal year = calendar year):

2025 (previous period)
  10.03.2025  102001 Bank        100,000 Dr  /  500 Sermaye            100,000 Cr
  01.05.2025  120 Alıcılar        20,000 Dr  /  600 Yurtiçi Satışlar     20,000 Cr
  01.09.2025  102001 Bank          1,000 Dr  /  120 Alıcılar              1,000 Cr
2026 (current period, end date 30.06.2026)
  01.02.2026  1200017 (a sub-account of 120 with a seventh digit) 5,000 Dr / 600 5,000 Cr
  15.02.2026  657 Reeskont Faiz Giderleri 300 Dr / 122 Alacak Senetleri Reeskontu (-) 300 Cr
  01.03.2026  632 Genel Yönetim Giderleri 1,500 Dr / 102001 Bank 1,500 Cr
  05.03.2026  254 Taşıtlar 10,000 Dr / 102001 Bank 10,000 Cr
  31.03.2026  632 Genel Yönetim Giderleri 800 Dr / 257 Birikmiş Amortismanlar (-) 800 Cr
  10.04.2026  153 Ticari Mallar 2,000 Dr / 102002 second bank, overdrawn 2,000 Cr
  30.06.2026  691 Dönem Kârı Vergi Karşılığı 400 Dr / 370 Vergi Karşılıkları 400 Cr

Neither 2025 nor 2026 is closed: the 2025 profit (20,000) shows on Geçmiş Yıllar Kârları, the
2026 profit (5,000 - 300 - 1,500 - 800 - 400 = 2,000) on Dönem Net Kârı.
"""

import csv
import datetime
import io
import re
import unittest

from odoo import Command
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.exceptions import AccessError
from odoo.modules.registry import Registry
from odoo.tests import tagged
from odoo.tests.common import get_db_name
from odoo.tools import file_open

from ..wizard.statement_run import year_back

END = datetime.date(2026, 6, 30)
YEAR_END = datetime.date(2025, 12, 31)
MODULE = "complete_l10n_tr_statements"


class TrStatementsCase(AccountTestInvoicingCommon):
    """The company with the Turkish chart and the helpers; the books are the subclass's."""

    @classmethod
    @AccountTestInvoicingCommon.setup_chart_template("tr")
    def setUpClass(cls):
        if "l10n_tr" not in Registry(get_db_name())._init_modules:
            raise unittest.SkipTest("l10n_tr is not installed")
        super().setUpClass()
        cls.company = cls.company_data["company"]
        cls.company.write({"fiscalyear_last_month": "12", "fiscalyear_last_day": 31})
        cls.misc = cls.company_data["default_journal_misc"]
        cls.bank = cls.company_data["default_journal_bank"].default_account_id

    @classmethod
    def acc(cls, ref):
        if isinstance(ref, str):
            return cls.env["account.chart.template"].with_company(cls.company).ref(ref)
        return ref

    @classmethod
    def post(cls, date, debit, credit, amount, lines=None, **vals):
        move = cls.env["account.move"].create(
            {
                "move_type": "entry",
                "date": date,
                "journal_id": cls.misc.id,
                "line_ids": lines
                or [
                    Command.create({"account_id": cls.acc(debit).id, "debit": amount}),
                    Command.create({"account_id": cls.acc(credit).id, "credit": amount}),
                ],
                **vals,
            }
        )
        move.action_post()
        return move

    @classmethod
    def lines(cls, *triples):
        return [
            Command.create({"account_id": cls.acc(ref).id, "debit": dr, "credit": cr})
            for ref, dr, cr in triples
        ]

    def run_wizard(self, statement, date_end=END, **vals):
        return self.env["complete.tr.statement.run"].create(
            {"statement": statement, "company_id": self.company.id, "date_end": date_end, **vals}
        )

    def values(self, statement, date_end=END, **vals):
        """{kpi name: (previous, current)} of the statement, None for no data."""
        instance = self.run_wizard(statement, date_end, **vals)._tr_instance()
        matrix = instance._compute_matrix()
        res = {}
        for row in matrix.iter_rows():
            if row.account_id:
                continue
            cells = []
            for cell in row.iter_cells():
                val = cell.val if cell else None
                cells.append(round(val, 2) if isinstance(val, int | float) else None)
            res[row.kpi.name] = tuple(cells)
        return res

    def current(self, statement, date_end=END, **vals):
        return {name: v[1] for name, v in self.values(statement, date_end, **vals).items()}


@tagged("post_install", "-at_install")
class TestTrStatements(TrStatementsCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.bank2 = (
            cls.env["account.journal"]
            .create(
                {"name": "Overdraft bank", "code": "TRB2", "type": "bank",
                 "company_id": cls.company.id}
            )
            .default_account_id
        )
        cls.sub120 = cls.env["account.account"].create(
            {
                "code": "1200017",
                "name": "Alıcılar - Ankara",
                "account_type": "asset_receivable",
                "reconcile": True,
                "company_ids": [Command.link(cls.company.id)],
            }
        )
        cls.post(datetime.date(2025, 3, 10), cls.bank, "tr500", 100000)
        cls.post(datetime.date(2025, 5, 1), "tr120", "tr600", 20000)
        cls.post(datetime.date(2025, 9, 1), cls.bank, "tr120", 1000)
        cls.post(datetime.date(2026, 2, 1), cls.sub120, "tr600", 5000)
        cls.post(datetime.date(2026, 2, 15), "tr657", "tr122", 300)
        cls.post(datetime.date(2026, 3, 1), "tr632", cls.bank, 1500)
        cls.post(datetime.date(2026, 3, 5), "tr254", cls.bank, 10000)
        cls.post(datetime.date(2026, 3, 31), "tr632", "tr257", 800)
        cls.post(datetime.date(2026, 4, 10), "tr153", cls.bank2, 2000)
        cls.tax = cls.post(END, "tr691", "tr370", 400)

    # -- balance sheet --------------------------------------------------------------------------

    def test_balance_sheet_lines(self):
        cur = self.current("balance")
        self.assertEqual(cur["a102"], 89500.0, "only the bank account with a debit balance")
        self.assertEqual(cur["a120"], 24000.0)
        self.assertEqual(cur["a122"], -300.0)
        self.assertEqual(cur["g12"], 23700.0)
        self.assertEqual(cur["a153"], 2000.0)
        self.assertEqual(cur["a254"], 10000.0)
        self.assertEqual(cur["a257"], -800.0)
        self.assertEqual(cur["g25"], 9200.0)
        self.assertEqual(cur["c1"], 89500.0 + 23700.0 + 2000.0)
        self.assertEqual(cur["total_assets"], 124400.0)
        self.assertEqual(cur["a300"], 2000.0, "the overdrawn bank on Banka Kredileri")
        self.assertEqual(cur["a370"], 400.0)
        self.assertEqual(cur["a500"], 100000.0)
        self.assertEqual(cur["g57"], 20000.0, "the unclosed 2025 result on Geçmiş Yıllar Kârları")
        self.assertEqual(cur["a590"], 2000.0, "the unclosed 2026 result on Dönem Net Kârı")
        self.assertIsNone(cur["a591"])
        self.assertEqual(cur["total_liabs"], 124400.0)
        self.assertIsNone(cur["check"])

    def test_balance_sheet_balances(self):
        expected = {
            # end date: (previous column, current column) of the totals
            END: (120000.0, 124400.0),
            YEAR_END: (None, 120000.0),  # nothing before 2025
            datetime.date(2026, 3, 1): (120000.0, 123200.0),
        }
        for date_end, (prev, cur) in expected.items():
            bs = self.values("balance", date_end)
            self.assertEqual(bs["total_assets"], (prev, cur), date_end)
            self.assertEqual(bs["total_liabs"], (prev, cur), date_end)
            self.assertEqual(bs["check"], (None, None), date_end)

    def test_sub_account_counts_under_its_ledger(self):
        cur = self.current("balance", datetime.date(2026, 2, 1))
        self.assertEqual(cur["a120"], 24000.0, "1200017 counts under 120 Alıcılar")

    def test_contra_reduces_its_group(self):
        cur = self.current("balance")
        self.assertEqual(cur["g12"], cur["a120"] + cur["a122"])
        self.assertLess(cur["a122"], 0)
        self.assertEqual(cur["g25"], cur["a254"] + cur["a257"])

    def test_balance_sheet_previous_period(self):
        """By default the previous column is the closing balance sheet of the previous year."""
        bs = self.values("balance")
        prev = {name: v[0] for name, v in bs.items()}
        self.assertEqual(prev["a102"], 101000.0)
        self.assertEqual(prev["a120"], 19000.0)
        self.assertIsNone(prev["a122"])
        self.assertEqual(prev["a500"], 100000.0)
        self.assertEqual(prev["a590"], 20000.0, "2025's result")
        self.assertIsNone(prev["g57"])
        self.assertEqual(prev["total_assets"], 120000.0)
        spans = [(p.date_from, p.date_to) for p in self.run_wizard("balance")._tr_instance()
                 .period_ids]
        self.assertEqual(spans, [(datetime.date(2025, 1, 1), YEAR_END),
                                 (datetime.date(2026, 1, 1), END)])

    def test_balance_sheet_previous_same_date(self):
        prev = {name: v[0] for name, v in self.values("balance", previous="same_date").items()}
        self.assertEqual(prev["a102"], 100000.0, "as of 30.06.2025, before the collection")
        self.assertEqual(prev["a120"], 20000.0)
        self.assertEqual(prev["total_assets"], 120000.0)
        self.assertEqual(prev["total_liabs"], 120000.0)

    def test_year_back_end_of_february(self):
        self.assertEqual(year_back(datetime.date(2028, 2, 29)), datetime.date(2027, 2, 28))
        self.assertEqual(year_back(datetime.date(2029, 2, 28)), datetime.date(2028, 2, 29))
        self.assertEqual(year_back(datetime.date(2027, 2, 27)), datetime.date(2026, 2, 27))
        self.assertEqual(year_back(datetime.date(2026, 6, 30)), datetime.date(2025, 6, 30))
        spans = self.env["complete.tr.statement.run"]._tr_spans(
            self.company, "income", datetime.date(2029, 2, 28)
        )
        self.assertEqual(spans, [(datetime.date(2028, 1, 1), datetime.date(2028, 2, 29)),
                                 (datetime.date(2029, 1, 1), datetime.date(2029, 2, 28))])

    def test_loss_shows_on_net_loss(self):
        self.post(datetime.date(2026, 6, 1), "tr632", self.bank, 5000)
        cur = self.current("balance")
        self.assertIsNone(cur["a590"])
        self.assertEqual(cur["a591"], -3000.0, "the year's loss as a deduction")
        self.assertEqual(cur["total_assets"], cur["total_liabs"])

    def test_wrong_side_balances(self):
        """A customer account with a credit balance shows on 340 Alınan Sipariş Avansları, a
        supplier account with a debit balance on 159 Verilen Sipariş Avansları, a receivable from
        and a payable to shareholders each on its side."""
        advance = self.env["account.account"].create(
            {"code": "1200099", "name": "Alıcılar - avans", "account_type": "asset_receivable",
             "reconcile": True, "company_ids": [Command.link(self.company.id)]}
        )
        self.post(datetime.date(2026, 5, 2), self.bank, advance, 700)
        self.post(datetime.date(2026, 5, 3), "tr320", self.bank, 300)
        self.post(datetime.date(2026, 5, 4), "tr331", self.bank, 250)
        cur = self.current("balance")
        self.assertEqual(cur["a120"], 24000.0, "the other customer accounts are unchanged")
        self.assertEqual(cur["a340"], 700.0)
        self.assertEqual(cur["a159"], 300.0)
        self.assertIsNone(cur["a320"])
        self.assertEqual(cur["a131"], 250.0)
        self.assertIsNone(cur["a331"])
        self.assertEqual(cur["a102"], 89500.0 + 700.0 - 300.0 - 250.0)
        self.assertEqual(cur["total_assets"], cur["total_liabs"])

    def test_long_term_wrong_side_balances(self):
        """MSUGT gross presentation also reclassifies long-term opposite-side balances:
        220 credit -> 440, 420 debit -> 259, and 231/232/233/236 <-> 431/432/433/436."""
        lt_cust_adv = self.env["account.account"].create(
            {"code": "2200099", "name": "Uzun vadeli alıcı avansı",
             "account_type": "asset_non_current", "company_ids": [Command.link(self.company.id)]}
        )
        self.post(datetime.date(2026, 5, 10), "tr220", self.bank, 1200)
        self.post(datetime.date(2026, 5, 11), self.bank, lt_cust_adv, 450)
        self.post(datetime.date(2026, 5, 12), "tr420", self.bank, 600)
        self.post(datetime.date(2026, 5, 13), self.bank, "tr231", 180)
        self.post(datetime.date(2026, 5, 14), "tr431", self.bank, 220)
        self.post(datetime.date(2026, 5, 15), self.bank, "tr236", 90)
        self.post(datetime.date(2026, 5, 16), "tr436", self.bank, 110)
        cur = self.current("balance")
        self.assertEqual(cur["a220"], 1200.0)
        self.assertEqual(cur["a440"], 450.0)
        self.assertEqual(cur["a259"], 600.0)
        self.assertIsNone(cur["a420"])
        self.assertEqual(cur["a231"], 220.0)
        self.assertEqual(cur["a431"], 180.0)
        self.assertEqual(cur["a236"], 110.0)
        self.assertEqual(cur["a436"], 90.0)
        self.assertEqual(cur["total_assets"], cur["total_liabs"])
        self.assertIsNone(cur["check"])

    def test_undistributed_earnings_account(self):
        """Odoo's undistributed earnings account (999999) counts as an earlier years' result."""
        unaffected = self.company.get_unaffected_earnings_account()
        self.assertTrue(unaffected.with_company(self.company).code.startswith("9"))
        self.post(datetime.date(2026, 1, 15), self.bank, unaffected, 1000)
        cur = self.current("balance")
        self.assertEqual(cur["g57"], 21000.0)
        self.assertEqual(cur["total_assets"], cur["total_liabs"])

    def test_closed_year_shows_590(self):
        """After the closing entries (6 to 690, 690 and 691 to 692, 692 to 590) both statements
        are unchanged: the balance sheet reads 590, the income statement leaves them out."""
        before_is = self.values("income")
        closing = [
            self.post(END, None, None, None, lines=self.lines(
                ("tr600", 5000, 0), ("tr657", 0, 300), ("tr632", 0, 2300), ("tr690", 0, 2400))),
            self.post(END, None, None, None, lines=self.lines(
                ("tr690", 2400, 0), ("tr691", 0, 400), ("tr692", 0, 2000))),
            self.post(END, "tr692", "tr590", 2000),
        ]
        self.assertTrue(all(move.tr_st_result_closing for move in closing))
        self.assertFalse(self.tax.tr_st_result_closing, "the tax provision is no closing")
        cur = self.current("balance")
        self.assertEqual(cur["a590"], 2000.0)
        self.assertEqual(cur["g57"], 20000.0)
        self.assertEqual(cur["total_assets"], cur["total_liabs"])
        self.assertEqual(self.values("income"), before_is)

    def test_result_closing_flag_follows_lines(self):
        move = self.post(END, "tr632", self.bank, 10)
        self.assertFalse(move.tr_st_result_closing)
        move.button_draft()
        move.line_ids[0].account_id = self.acc("tr690")
        self.assertTrue(move.tr_st_result_closing)

    def test_show_all_lines(self):
        labels = [r["label"] for r in self.run_wizard("balance")._tr_instance().compute()["body"]]
        self.assertNotIn("2. Cheques Received", labels)
        instance = self.run_wizard("balance", show_all_lines=True)._tr_instance()
        body = instance.compute()["body"]
        labels = [r["label"] for r in body]
        self.assertIn("2. Cheques Received", labels)
        self.assertNotIn("Result of the year", labels, "the helper rows stay hidden")
        row = body[labels.index("B. Marketable Securities")]
        self.assertEqual([c["val"] for c in row["cells"]], [None, None], "blank, not 0.00")

    # -- income statement -----------------------------------------------------------------------

    def test_income_statement_lines(self):
        cur = self.current("income")
        self.assertEqual(cur["a600"], 5000.0)
        self.assertEqual(cur["g60"], 5000.0)
        self.assertEqual(cur["net_sales"], 5000.0)
        self.assertEqual(cur["gross_profit"], 5000.0)
        self.assertEqual(cur["a632"], -2300.0)
        self.assertEqual(cur["operating_profit"], 2700.0)
        self.assertEqual(cur["a657"], -300.0)
        self.assertEqual(cur["ordinary_profit"], 2400.0)
        self.assertEqual(cur["period_profit"], 2400.0)
        self.assertEqual(cur["g69"], -400.0)
        self.assertEqual(cur["net_profit"], 2000.0)

    def test_net_result_equals_result_accounts(self):
        cur = self.current("income")["net_profit"]
        accounts = self.env["account.account"].with_company(self.company).search(
            [("code", "=like", "6%"), ("company_ids", "=", self.company.id)]
        )
        lines = self.env["account.move.line"].search(
            [("account_id", "in", accounts.ids), ("date", ">=", "2026-01-01"),
             ("date", "<=", END), ("parent_state", "=", "posted")]
        )
        self.assertAlmostEqual(cur, -sum(lines.mapped("balance")), 2)
        self.assertEqual(cur, self.current("balance")["a590"])

    def test_income_statement_previous_period(self):
        prev = {name: v[0] for name, v in self.values("income").items()}
        self.assertEqual(prev["a600"], 20000.0)
        self.assertIsNone(prev["a632"])
        self.assertEqual(prev["net_profit"], 20000.0)
        spans = [(p.date_from, p.date_to) for p in self.run_wizard("income")._tr_instance()
                 .period_ids]
        self.assertEqual(spans, [(datetime.date(2025, 1, 1), datetime.date(2025, 6, 30)),
                                 (datetime.date(2026, 1, 1), END)])

    # -- the regulation's lines -----------------------------------------------------------------

    def test_every_balance_sheet_code_is_placed_once(self):
        """Each three-digit code of classes 1 to 5 counts once: on one line by its balance, or
        split by the side of each account's balance between two lines (pbale and nbale)."""
        report = self.env.ref(f"{MODULE}.tr_st_bs")
        plain, positive, negative = {}, {}, {}
        helpers = {}
        for kpi in report.kpi_ids:
            for field, selector in re.findall(r"\b(bal|pbal|nbal)e\[([0-9%,]+)\]",
                                              kpi.expression or ""):
                target = {"bal": plain, "pbal": positive, "nbal": negative}[field]
                if kpi.name in ("prior59",):
                    target = helpers
                for prefix in selector.split(","):
                    prefix = prefix.rstrip("%")
                    if len(prefix) < 3 and not (len(prefix) == 2 and prefix[0] in "12345"):
                        continue  # the helpers' class prefixes 6% and 7%
                    codes = [prefix] if len(prefix) == 3 else [f"{prefix}{d}" for d in range(10)]
                    for code in codes:
                        target.setdefault(code, []).append(kpi.name)
        for code in (str(n) for n in range(100, 600)):
            if code in ("590", "591"):
                self.assertEqual(helpers.get(code), ["prior59"])
                continue
            placed = len(plain.get(code, []))
            split = len(positive.get(code, [])) == len(negative.get(code, [])) == 1
            self.assertEqual(placed + (1 if split else 0), 1,
                             f"{code}: {plain.get(code)} {positive.get(code)} {negative.get(code)}")
            self.assertFalse(placed and (positive.get(code) or negative.get(code)), code)

    # -- output and access ----------------------------------------------------------------------

    def readonly_user(self, login="tr_st_readonly", group="account.group_account_readonly"):
        return self.env["res.users"].create(
            {
                "name": f"TR user {login}",
                "login": login,
                "company_id": self.company.id,
                "company_ids": [Command.set(self.company.ids)],
                "group_ids": [Command.set([self.env.ref(group).id])],
            }
        )

    def test_pdf_and_xlsx(self):
        """Screen, PDF and spreadsheet, rendered as a read-only accounting user."""
        # without a document layout Odoo asks for one before the first PDF
        self.company.external_report_layout_id = self.env.ref("web.external_layout_standard")
        user = self.readonly_user()
        wizard = (
            self.env["complete.tr.statement.run"]
            .with_user(user)
            .create({"statement": "balance", "company_id": self.company.id, "date_end": END})
        )
        pdf, xlsx = wizard.action_pdf(), wizard.action_xlsx()
        self.assertEqual(pdf["report_name"], "mis_builder.report_mis_report_instance")
        self.assertEqual(xlsx["report_name"], "mis_builder.mis_report_instance_xlsx")
        self.assertEqual(wizard.action_show()["res_model"], "mis.report.instance")
        instance = wizard._tr_instance()
        reports = self.env["ir.actions.report"].with_user(user)
        html = reports._render_qweb_html(
            "mis_builder.qweb_pdf_export", instance.ids, data={"dummy": True}
        )[0].decode()
        self.assertIn("A. Liquid Assets", html)
        self.assertIn("89,500.00", html)
        data, fmt = reports._render(
            "mis_builder.mis_report_instance_xlsx", instance.ids, data={"dummy": True}
        )
        self.assertEqual(fmt, "xlsx")
        import openpyxl

        sheet = openpyxl.load_workbook(io.BytesIO(data), data_only=True).active
        rows = {
            str(row[0]).strip(): row[1:] for row in sheet.iter_rows(values_only=True)
            if row and row[0]
        }
        self.assertEqual(rows["3. Banks"][1], 89500.0)
        self.assertEqual(rows["TOTAL ASSETS"][1], 124400.0)

    def test_turkish_labels(self):
        self.env["res.lang"]._activate_lang("tr_TR")
        self.env["ir.module.module"]._load_module_terms([MODULE], ["tr_TR"], overwrite=True)
        env = self.env(context=dict(self.env.context, lang="tr_TR"))
        self.env.user.lang = "tr_TR"
        instance = self.run_wizard("balance").with_env(env)._tr_instance().with_env(env)
        labels = [row["label"] for row in instance.compute()["body"]]
        for label in (
            "I. DÖNEN VARLIKLAR", "A. Hazır Değerler", "3. Bankalar",
            "3. Alacak Senetleri Reeskontu (-)", "AKTİF (VARLIKLAR) TOPLAMI",
            "F. Dönem Net Kârı (Zararı)", "PASİF (KAYNAKLAR) TOPLAMI",
        ):
            self.assertIn(label, labels)
        header = instance.compute()["header"][0]["cols"]
        self.assertTrue(header[0]["label"].startswith("Önceki Dönem"), header)
        self.assertTrue(header[1]["label"].startswith("Cari Dönem"), header)
        self.assertEqual(env.ref(f"{MODULE}.tr_st_is").name, "Ayrıntılı Gelir Tablosu")

    def test_accountant_can_run(self):
        """A read-only accounting user and a billing administrator run the statement: the
        temporary instance is theirs to read, though mis_builder lets only managers create
        instances."""
        for group in ("account.group_account_readonly", "account.group_account_manager"):
            user = self.readonly_user(f"tr_st_{group}", group)
            wizard = (
                self.env["complete.tr.statement.run"]
                .with_user(user)
                .create({"statement": "income", "company_id": self.company.id, "date_end": END})
            )
            action = wizard.action_show()
            instance = self.env["mis.report.instance"].with_user(user).browse(action["res_id"])
            self.assertEqual(instance.compute()["body"][0]["label"], "A. GROSS SALES", group)

    def test_forged_company_is_refused(self):
        other = self.env["res.company"].create({"name": "Not mine"})
        user = self.readonly_user()
        wizard = (
            self.env["complete.tr.statement.run"]
            .with_user(user)
            .create({"statement": "balance", "company_id": other.id, "date_end": END})
        )
        with self.assertRaises(AccessError):
            wizard.action_show()

    def test_closing_filter_without_closing_module(self):
        wizard = self.run_wizard("balance")
        if "closing_type" in self.env["account.move"]._fields:
            self.assertIn("closing_type", wizard._tr_closing_filter(END))
        else:
            self.assertEqual(wizard._tr_closing_filter(END), "[]")
        self.assertEqual(self.run_wizard("income")._tr_closing_filter(END), "[]")


@tagged("post_install", "-at_install")
class TestTrStatementsClosed(TrStatementsCase):
    """The year 2025 closed in the books: result closing (6 to 690 to 692 to 590) on 31.12.2025,
    recognised by the module's own flag (lines on 690/692) in every run.

    When account_fiscal_year_closing is installed (its field ``closing_type`` on journal
    entries), the books also hold the closing entry (kapanış kaydı, type "closing") on
    31.12.2025 and the opening entry (açılış kaydı, type "opening") on 01.01.2026; every amount
    below is the same, since the closing entry is left out of the column of its date. Without
    that module the kapanış kaydı cannot be told from other entries, so it is not posted and
    only ``test_s1_closing_entry_left_out`` is skipped. ``--test-tags /complete_l10n_tr_statements``
    on a database with both modules runs all of it."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.with_closing_type = "closing_type" in cls.env["account.move"]._fields
        cls.post(datetime.date(2025, 3, 10), cls.bank, "tr500", 100000)
        cls.post(datetime.date(2025, 5, 1), "tr120", "tr600", 20000)
        cls.result_moves = [
            cls.post(YEAR_END, "tr600", "tr690", 20000),
            cls.post(YEAR_END, "tr690", "tr692", 20000),
            cls.post(YEAR_END, "tr692", "tr590", 20000),
        ]
        cls.closing = cls.opening = cls.env["account.move"]
        if cls.with_closing_type:
            balances = (("tr500", 100000, 0), ("tr590", 20000, 0),
                        (cls.bank, 0, 100000), ("tr120", 0, 20000))
            cls.closing = cls.post(YEAR_END, None, None, None, lines=cls.lines(*balances),
                                   closing_type="closing")
            cls.opening = cls.post(
                datetime.date(2026, 1, 1), None, None, None,
                lines=cls.lines(*((ref, cr, dr) for ref, dr, cr in balances)),
                closing_type="opening",
            )
        cls.post(datetime.date(2026, 2, 1), "tr120", "tr600", 5000)
        cls.post(datetime.date(2026, 3, 1), "tr632", cls.bank, 3000)

    def test_flags(self):
        self.assertTrue(all(m.tr_st_result_closing for m in self.result_moves))
        self.assertFalse(self.closing.tr_st_result_closing)
        self.assertFalse(self.opening.tr_st_result_closing)

    def test_s1_closing_entry_left_out(self):
        """The kapanış kaydı of 31.12.2025 zeroes every balance sheet account; the balance sheet
        of that date is drawn up before it, the one of the next day after it and the opening."""
        if not self.with_closing_type:
            self.skipTest("account_fiscal_year_closing is not installed: no closing type")
        self.assertEqual(self.closing.closing_type, "closing")
        self.assertEqual(self.closing.date, YEAR_END)
        self.assertEqual(self.closing.state, "posted")
        cur = self.current("balance", YEAR_END)
        self.assertEqual(cur["a102"], 100000.0, "not 0: the closing entry is left out")
        self.assertEqual(cur["a500"], 100000.0)
        self.assertEqual(cur["total_assets"], 120000.0)
        filt = self.run_wizard("balance", YEAR_END)._tr_closing_filter(YEAR_END)
        self.assertIn("closing_type", filt)
        # the next day: the closing entry stays (dated before), the opening restores
        nxt = self.current("balance", datetime.date(2026, 1, 1))
        self.assertEqual(nxt["a102"], 100000.0)
        self.assertEqual(nxt["total_assets"], 120000.0)
        self.assertEqual(nxt["total_liabs"], 120000.0)
        self.assertEqual(nxt["g57"], 20000.0)

    def test_balance_sheet_on_the_closing_date(self):
        """The balance sheet of 31.12.2025 is drawn up before the closing entry."""
        cur = self.current("balance", YEAR_END)
        self.assertEqual(cur["a102"], 100000.0)
        self.assertEqual(cur["a120"], 20000.0)
        self.assertEqual(cur["a500"], 100000.0)
        self.assertEqual(cur["a590"], 20000.0, "the closed result of 2025 on 590")
        self.assertIsNone(cur["g57"])
        self.assertEqual(cur["total_assets"], 120000.0)
        self.assertEqual(cur["total_liabs"], 120000.0)

    def test_balance_sheet_of_the_next_year(self):
        """On 30.06.2026 the closing and opening entries cancel out; last year's profit, still on
        590 awaiting distribution, shows on Geçmiş Yıllar Kârları, the year's own on V.F.1."""
        bs = self.values("balance")
        cur = {name: v[1] for name, v in bs.items()}
        prev = {name: v[0] for name, v in bs.items()}
        self.assertEqual(cur["a102"], 97000.0)
        self.assertEqual(cur["a120"], 25000.0)
        self.assertEqual(cur["a590"], 2000.0)
        self.assertEqual(cur["g57"], 20000.0)
        self.assertEqual(cur["total_assets"], 122000.0)
        self.assertEqual(cur["total_liabs"], 122000.0)
        # the previous column ends on the closing date, before the closing entry
        self.assertEqual(prev["a102"], 100000.0)
        self.assertEqual(prev["a590"], 20000.0)
        self.assertIsNone(prev["g57"])
        self.assertEqual(prev["total_assets"], 120000.0)
        self.assertEqual(prev["total_liabs"], 120000.0)

    def test_income_statement_of_both_years(self):
        cur_2025 = self.current("income", YEAR_END)
        self.assertEqual(cur_2025["a600"], 20000.0, "the closing to 690 is left out")
        self.assertEqual(cur_2025["net_profit"], 20000.0)
        inc = self.values("income")
        self.assertEqual(inc["a600"], (20000.0, 5000.0))
        self.assertEqual(inc["a632"], (None, -3000.0))
        self.assertEqual(inc["net_profit"], (20000.0, 2000.0))


@tagged("post_install", "-at_install")
class TestTrStatementsContra(TrStatementsCase):
    """Every account the chart marks (-) in classes 1 to 5 lands on a line marked (-) and a
    balance on it reduces its group."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        with file_open("l10n_tr/data/template/account.account-tr.csv") as handle:
            rows = list(csv.DictReader(handle))
        cls.contras = sorted(
            row["code"] for row in rows
            if "(-)" in row["name@tr"] and len(row["code"]) == 3 and row["code"][0] in "12345"
        )
        cls.amounts = {}
        for index, code in enumerate(cls.contras):
            amount = 100.0 + index
            cls.amounts[code] = amount
            if code[0] in "12":  # an asset contra has a credit balance
                cls.post(END, "tr570", f"tr{code}", amount)
            else:  # a liability or equity contra has a debit balance
                cls.post(END, f"tr{code}", "tr181", amount)

    def test_contra_list(self):
        for code in ("103", "122", "129", "257", "268", "302", "322", "501", "580", "591"):
            self.assertIn(code, self.contras)

    def test_each_contra_reduces_its_group(self):
        report = self.env.ref(f"{MODULE}.tr_st_bs")
        kpis = {kpi.name: kpi for kpi in report.kpi_ids}
        cur = self.current("balance")
        by_group = {}
        for code in self.contras:
            name = "g58" if code in ("580", "591") else f"a{code}"
            label = kpis[name].description
            self.assertTrue(label.endswith("(-)"), f"{code}: {label}")
            if name == "g58":
                group = "g58"
            else:
                group = next(k.name for k in report.kpi_ids if k.name.startswith("g")
                             and re.search(rf"\b{name}\b", k.expression or ""))
                self.assertEqual(cur[name], -self.amounts[code], code)
            by_group.setdefault(group, []).append(self.amounts[code])
        for group, amounts in by_group.items():
            # the counterparts (570, 181) sit in groups without contras
            self.assertAlmostEqual(cur[group], -sum(amounts), 2, group)
        self.assertEqual(cur["total_assets"], cur["total_liabs"])
