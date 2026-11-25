# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""The detailed balance sheet and income statement on a company with the Turkish chart.

The books (Turkish lira, fiscal year = calendar year):

2025 (previous period)
  10.03.2025  102001 Bank        100,000 Dr  /  500 Sermaye            100,000 Cr
  01.05.2025  120 Alıcılar        20,000 Dr  /  600 Yurtiçi Satışlar     20,000 Cr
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
import datetime
import io
import unittest

from odoo import Command
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.modules.registry import Registry
from odoo.tests import tagged
from odoo.tests.common import get_db_name

END = datetime.date(2026, 6, 30)
MODULE = "complete_l10n_tr_statements"


@tagged("post_install", "-at_install")
class TestTrStatements(AccountTestInvoicingCommon):
    @classmethod
    @AccountTestInvoicingCommon.setup_chart_template("tr")
    def setUpClass(cls):
        if "l10n_tr" not in Registry(get_db_name())._init_modules:
            raise unittest.SkipTest("l10n_tr is not installed")
        super().setUpClass()
        cls.company = cls.company_data["company"]
        cls.company.write({"fiscalyear_last_month": "12", "fiscalyear_last_day": 31})
        cls.bank = cls.company_data["default_journal_bank"].default_account_id
        cls.bank2 = (
            cls.env["account.journal"]
            .create(
                {
                    "name": "Overdraft bank",
                    "code": "TRB2",
                    "type": "bank",
                    "company_id": cls.company.id,
                }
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
        cls.misc = cls.company_data["default_journal_misc"]
        cls.post(datetime.date(2025, 3, 10), cls.bank, "tr500", 100000)
        cls.post(datetime.date(2025, 5, 1), "tr120", "tr600", 20000)
        cls.post(datetime.date(2026, 2, 1), cls.sub120, "tr600", 5000)
        cls.post(datetime.date(2026, 2, 15), "tr657", "tr122", 300)
        cls.post(datetime.date(2026, 3, 1), "tr632", cls.bank, 1500)
        cls.post(datetime.date(2026, 3, 5), "tr254", cls.bank, 10000)
        cls.post(datetime.date(2026, 3, 31), "tr632", "tr257", 800)
        cls.post(datetime.date(2026, 4, 10), "tr153", cls.bank2, 2000)
        cls.post(END, "tr691", "tr370", 400)

    @classmethod
    def acc(cls, ref):
        if isinstance(ref, str):
            return cls.env["account.chart.template"].with_company(cls.company).ref(ref)
        return ref

    @classmethod
    def post(cls, date, debit, credit, amount, lines=None):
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
            }
        )
        move.action_post()
        return move

    # -- helpers --------------------------------------------------------------------------------

    def run_wizard(self, statement, date_end=END, **vals):
        return self.env["complete.tr.statement.run"].create(
            {
                "statement": statement,
                "company_id": self.company.id,
                "date_end": date_end,
                **vals,
            }
        )

    def values(self, statement, date_end=END):
        """{kpi name: (previous, current)} of the statement, None for no data."""
        instance = self.run_wizard(statement, date_end)._tr_instance()
        matrix = instance._compute_matrix()
        res = {}
        for row in matrix.iter_rows():
            if row.account_id:
                continue
            vals = []
            for cell in row.iter_cells():
                val = cell.val if cell else None
                vals.append(None if not isinstance(val, int | float) else round(val, 2))
            res[row.kpi.name] = tuple(vals)
        return res

    # -- balance sheet --------------------------------------------------------------------------

    def test_balance_sheet_lines(self):
        bs = self.values("balance")
        cur = {name: vals[1] for name, vals in bs.items()}
        self.assertEqual(cur["a102"], 88500.0, "only the bank account with a debit balance")
        self.assertEqual(cur["a120"], 25000.0)
        self.assertEqual(cur["a122"], -300.0)
        self.assertEqual(cur["g12"], 24700.0)
        self.assertEqual(cur["a153"], 2000.0)
        self.assertEqual(cur["a254"], 10000.0)
        self.assertEqual(cur["a257"], -800.0)
        self.assertEqual(cur["g25"], 9200.0)
        self.assertEqual(cur["c1"], 88500.0 + 24700.0 + 2000.0)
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
        for date_end in (END, datetime.date(2025, 12, 31), datetime.date(2026, 3, 1)):
            bs = self.values("balance", date_end)
            for col in (0, 1):
                self.assertAlmostEqual(
                    bs["total_assets"][col] or 0.0, bs["total_liabs"][col] or 0.0, 2,
                    f"assets = liabilities and equity on {date_end}, column {col}",
                )

    def test_sub_account_counts_under_its_ledger(self):
        bs = self.values("balance", datetime.date(2026, 2, 1))
        self.assertEqual(bs["a120"][1], 25000.0, "1200017 counts under 120 Alıcılar")

    def test_contra_reduces_its_group(self):
        bs = self.values("balance")
        self.assertEqual(bs["g12"][1], bs["a120"][1] + bs["a122"][1])
        self.assertLess(bs["a122"][1], 0)
        self.assertEqual(bs["g25"][1], bs["a254"][1] + bs["a257"][1])

    def test_balance_sheet_previous_period(self):
        bs = self.values("balance")
        prev = {name: vals[0] for name, vals in bs.items()}
        self.assertEqual(prev["a102"], 100000.0)
        self.assertEqual(prev["a120"], 20000.0)
        self.assertIsNone(prev["a122"])
        self.assertEqual(prev["a500"], 100000.0)
        self.assertEqual(prev["a590"], 20000.0, "2025's result as of 30.06.2025")
        self.assertIsNone(prev["g57"])
        self.assertEqual(prev["total_assets"], 120000.0)
        self.assertEqual(prev["total_liabs"], 120000.0)

    def test_loss_shows_on_net_loss(self):
        self.post(datetime.date(2026, 6, 1), "tr632", self.bank, 5000)
        cur = {name: vals[1] for name, vals in self.values("balance").items()}
        self.assertIsNone(cur["a590"])
        self.assertEqual(cur["a591"], -3000.0, "the year's loss as a deduction")
        self.assertEqual(cur["total_assets"], cur["total_liabs"])

    def test_closed_year_shows_590(self):
        """After the closing entries (6 to 690, 690 and 691 to 692, 692 to 590) both statements
        are unchanged: the balance sheet reads 590, the income statement leaves them out."""
        before_is = self.values("income")
        a = self.acc
        close = [
            ("tr600", 5000, 0), ("tr657", 0, 300), ("tr632", 0, 2300), ("tr690", 0, 2400),
        ]
        self.post(END, None, None, None, lines=[
            Command.create({"account_id": a(ref).id, "debit": dr, "credit": cr})
            for ref, dr, cr in close
        ])
        self.post(END, None, None, None, lines=[
            Command.create({"account_id": a("tr690").id, "debit": 2400}),
            Command.create({"account_id": a("tr691").id, "credit": 400}),
            Command.create({"account_id": a("tr692").id, "credit": 2000}),
        ])
        self.post(END, "tr692", "tr590", 2000)
        cur = {name: vals[1] for name, vals in self.values("balance").items()}
        self.assertEqual(cur["a590"], 2000.0)
        self.assertEqual(cur["total_assets"], cur["total_liabs"])
        self.assertEqual(self.values("income"), before_is)

    # -- income statement -----------------------------------------------------------------------

    def test_income_statement_lines(self):
        inc = self.values("income")
        cur = {name: vals[1] for name, vals in inc.items()}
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
        cur = self.values("income")["net_profit"][1]
        accounts = self.env["account.account"].with_company(self.company).search(
            [("code", "=like", "6%"), ("company_ids", "=", self.company.id)]
        )
        lines = self.env["account.move.line"].search(
            [
                ("account_id", "in", accounts.ids),
                ("date", ">=", "2026-01-01"),
                ("date", "<=", END),
                ("parent_state", "=", "posted"),
            ]
        )
        self.assertAlmostEqual(cur, -sum(lines.mapped("balance")), 2)
        self.assertEqual(cur, self.values("balance")["a590"][1])

    def test_income_statement_previous_period(self):
        prev = {name: vals[0] for name, vals in self.values("income").items()}
        self.assertEqual(prev["a600"], 20000.0)
        self.assertIsNone(prev["a632"])
        self.assertEqual(prev["net_profit"], 20000.0)
        instance = self.run_wizard("income")._tr_instance()
        spans = [(p.date_from, p.date_to) for p in instance.period_ids]
        self.assertEqual(
            spans,
            [
                (datetime.date(2025, 1, 1), datetime.date(2025, 6, 30)),
                (datetime.date(2026, 1, 1), datetime.date(2026, 6, 30)),
            ],
        )

    # -- the regulation's lines -----------------------------------------------------------------

    def test_every_balance_sheet_code_is_placed_once(self):
        """Each three-digit code of classes 1 to 5 counts on exactly one line."""
        report = self.env.ref(f"{MODULE}.tr_st_bs")
        import re

        found = {}
        for kpi in report.kpi_ids:
            if kpi.name in ("res_cur", "res_prev"):
                continue
            for sel in re.findall(r"bale\[([0-9%,]+)\]", kpi.expression or ""):
                if kpi.name == "a300" and sel == "102%":
                    continue
                for prefix in sel.split(","):
                    prefix = prefix.rstrip("%")
                    codes = [prefix] if len(prefix) == 3 else [f"{prefix}{d}" for d in range(10)]
                    for code in codes:
                        found.setdefault(code, []).append(kpi.name)
        for code in (f"{n}" for n in range(100, 600)):
            self.assertEqual(len(found.get(code, [])), 1, f"{code}: {found.get(code)}")

    # -- output ---------------------------------------------------------------------------------

    def test_pdf_and_xlsx(self):
        # without a document layout Odoo asks for one before the first PDF
        self.company.external_report_layout_id = self.env.ref("web.external_layout_standard")
        wizard = self.run_wizard("balance")
        pdf, xlsx = wizard.action_pdf(), wizard.action_xlsx()
        self.assertEqual(pdf["report_name"], "mis_builder.report_mis_report_instance")
        self.assertEqual(xlsx["report_name"], "mis_builder.mis_report_instance_xlsx")
        self.assertEqual(wizard.action_show()["res_model"], "mis.report.instance")
        instance = wizard._tr_instance()
        html = self.env["ir.actions.report"]._render_qweb_html(
            "mis_builder.qweb_pdf_export", instance.ids, data={"dummy": True}
        )[0].decode()
        self.assertIn("A. Liquid Assets", html)
        self.assertIn("88,500.00", html)
        data, fmt = self.env["ir.actions.report"]._render(
            "mis_builder.mis_report_instance_xlsx", instance.ids, data={"dummy": True}
        )
        self.assertEqual(fmt, "xlsx")
        import openpyxl

        sheet = openpyxl.load_workbook(io.BytesIO(data), data_only=True).active
        rows = {
            str(row[0]).strip(): row[1:]
            for row in sheet.iter_rows(values_only=True)
            if row and row[0]
        }
        self.assertEqual(rows["3. Banks"][1], 88500.0)
        self.assertEqual(rows["TOTAL ASSETS"][1], 124400.0)

    def test_turkish_labels(self):
        self.env["res.lang"]._activate_lang("tr_TR")
        self.env["ir.module.module"]._load_module_terms([MODULE], ["tr_TR"], overwrite=True)
        env = self.env(context=dict(self.env.context, lang="tr_TR"))
        self.env.user.lang = "tr_TR"
        instance = (
            self.run_wizard("balance").with_env(env)._tr_instance().with_env(env)
        )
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
        self.assertEqual(
            env.ref(f"{MODULE}.tr_st_is").name, "Ayrıntılı Gelir Tablosu"
        )

    def test_accountant_can_run(self):
        """A read-only accounting user runs the statement: the temporary instance is theirs to
        read, though mis_builder lets only managers create instances."""
        for group in ("account.group_account_readonly", "account.group_account_manager"):
            user = self.env["res.users"].create(
                {
                    "name": f"TR user {group}",
                    "login": f"tr_st_{group}",
                    "company_id": self.company.id,
                    "company_ids": [Command.set(self.company.ids)],
                    "group_ids": [Command.set([self.env.ref(group).id])],
                }
            )
            wizard = (
                self.env["complete.tr.statement.run"]
                .with_user(user)
                .create({"statement": "income", "company_id": self.company.id, "date_end": END})
            )
            action = wizard.action_show()
            instance = self.env["mis.report.instance"].with_user(user).browse(action["res_id"])
            self.assertEqual(instance.compute()["body"][0]["label"], "A. GROSS SALES", group)

    def test_closing_filter_without_closing_module(self):
        wizard = self.run_wizard("balance")
        if "closing_type" in self.env["account.move"]._fields:
            self.assertIn("closing_type", wizard._tr_closing_filter(END))
        else:
            self.assertEqual(wizard._tr_closing_filter(END), "[]")
        self.assertEqual(self.run_wizard("income")._tr_closing_filter(END), "[]")
