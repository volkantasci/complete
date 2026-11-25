# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Review round Türkiye 1: tests named after the reviewer's claims (S2, S3, S4).

S1 (closed-year tests and the closing entry) is in ``test_statements.TestTrStatementsClosed``.
"""

import datetime
import io

from odoo import Command
from odoo.tests import tagged

from .test_statements import END, YEAR_END, TrStatementsCase

PREV_END = datetime.date(2025, 6, 30)
OUTSIDE_ASSETS = "Accounts outside the uniform chart (assets)"
OUTSIDE_LIABS = "Accounts outside the uniform chart (liabilities and equity)"
CHECK = "Difference between assets and liabilities (check)"


class TrOutputMixin:
    """What the screen, the PDF and the spreadsheet print."""

    def screen(self, instance):
        """{label: [cell values]} of the rows the preview shows."""
        return {r["label"]: [c.get("val") for c in r["cells"]] for r in instance.compute()["body"]}

    def pdf_html(self, instance):
        self.company.external_report_layout_id = self.env.ref("web.external_layout_standard")
        return self.env["ir.actions.report"]._render_qweb_html(
            "mis_builder.qweb_pdf_export", instance.ids, data={"dummy": True}
        )[0].decode()

    def xlsx_rows(self, instance):
        """The spreadsheet's rows as lists of cell values, top to bottom."""
        import openpyxl

        data, fmt = self.env["ir.actions.report"]._render(
            "mis_builder.mis_report_instance_xlsx", instance.ids, data={"dummy": True}
        )
        self.assertEqual(fmt, "xlsx")
        sheet = openpyxl.load_workbook(io.BytesIO(data), data_only=True).active
        return [list(row) for row in sheet.iter_rows(values_only=True)]

    def xlsx_by_label(self, instance):
        return {
            str(row[0]).strip(): row[1:3]
            for row in self.xlsx_rows(instance) if row and row[0]
        }


@tagged("post_install", "-at_install")
class TestTrReviewTwoOpenYears(TrStatementsCase):
    """S2: neither 2024 nor 2025 is closed when the 2026 balance sheet is drawn up.

    2024: capital 50,000 in the bank; sales on credit 10,000 (profit 10,000)
    2025: general administrative expenses 14,000 paid (loss 14,000)
    2026: sales on credit 3,000, expenses 1,000 paid (profit 2,000 up to 30.06.2026)
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.post(datetime.date(2024, 2, 1), cls.bank, "tr500", 50000)
        cls.post(datetime.date(2024, 6, 1), "tr120", "tr600", 10000)
        cls.post(datetime.date(2025, 4, 1), "tr632", cls.bank, 14000)
        cls.post(datetime.date(2026, 2, 1), "tr120", "tr600", 3000)
        cls.post(datetime.date(2026, 3, 1), "tr632", cls.bank, 1000)

    def test_s2_two_open_years_each_on_its_line(self):
        bs = self.values("balance")
        prev = {name: v[0] for name, v in bs.items()}
        cur = {name: v[1] for name, v in bs.items()}
        # 30.06.2026: the year's own profit on V.F.1, the two earlier years together on V.E
        self.assertEqual(cur["a590"], 2000.0)
        self.assertIsNone(cur["a591"])
        self.assertEqual(cur["g58"], -4000.0, "10,000 profit of 2024 less 14,000 loss of 2025")
        self.assertIsNone(cur["g57"])
        self.assertEqual(cur["total_assets"], 35000.0 + 13000.0)
        self.assertEqual(cur["total_liabs"], 48000.0, "each result counted once")
        self.assertIsNone(cur["check"])
        # 31.12.2025: 2025's loss is that year's result, 2024's profit an earlier year's
        self.assertEqual(prev["a591"], -14000.0)
        self.assertIsNone(prev["a590"])
        self.assertEqual(prev["g57"], 10000.0)
        self.assertIsNone(prev["g58"])
        self.assertEqual(prev["total_assets"], 46000.0)
        self.assertEqual(prev["total_liabs"], 46000.0)

    def test_s2_year_result_is_the_years_income_statement(self):
        """The balance sheet's year result equals the net result of the income statement of
        the same fiscal year, in each column; earlier years stay out of it."""
        bs, inc = self.values("balance"), self.values("income", previous="same_date")
        self.assertEqual(bs["a590"][1], inc["net_profit"][1])
        bs_2025 = self.values("balance", YEAR_END)
        inc_2025 = self.values("income", YEAR_END)
        self.assertEqual(bs_2025["a591"][1], inc_2025["net_profit"][1])
        self.assertEqual(bs_2025["a590"][0], inc_2025["net_profit"][0], "2024 in the left column")
        self.assertEqual(inc_2025["net_profit"], (10000.0, -14000.0))


@tagged("post_install", "-at_install")
class TestTrReviewEmptyRows(TrOutputMixin, TrStatementsCase):
    """S3: the rows "outside the uniform chart" and the check row, on screen, in the PDF and in
    the spreadsheet, with "Show All Lines" off (the default) and on."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.post(datetime.date(2026, 1, 10), cls.bank, "tr500", 10000)
        cls.post(datetime.date(2026, 2, 1), "tr120", "tr600", 1000)
        cls.outside = cls.env["account.account"].create(
            {"code": "140001", "name": "Group 14 (empty in the uniform chart)",
             "account_type": "asset_current", "company_ids": [Command.link(cls.company.id)]}
        )
        cls.stray = cls.env["account.account"].create(
            {"code": "800001", "name": "Class 8 asset (on no statement line)",
             "account_type": "asset_current", "company_ids": [Command.link(cls.company.id)]}
        )

    def assert_absent(self, labels, instance):
        screen, html = self.screen(instance), self.pdf_html(instance)
        xlsx = self.xlsx_by_label(instance)
        for label in labels:
            self.assertNotIn(label, screen)
            self.assertNotIn(label, html)
            self.assertNotIn(label, xlsx)

    def test_s3_empty_rows_not_printed(self):
        for show_all in (False, True):
            instance = self.run_wizard("balance", show_all_lines=show_all)._tr_instance()
            self.assert_absent((OUTSIDE_ASSETS, OUTSIDE_LIABS, CHECK), instance)
            if show_all:
                self.assertIn("2. Cheques Received", self.screen(instance))
        instance = self.run_wizard("income", show_all_lines=True)._tr_instance()
        self.assertNotIn("Result accounts outside the uniform chart", self.screen(instance))

    def test_s3_outside_row_with_amount(self):
        self.post(datetime.date(2026, 3, 1), self.outside, self.bank, 600)
        instance = self.run_wizard("balance")._tr_instance()
        self.assertEqual(self.screen(instance)[OUTSIDE_ASSETS], [None, 600.0])
        self.assertIn(OUTSIDE_ASSETS, self.pdf_html(instance))
        self.assertEqual(self.xlsx_by_label(instance)[OUTSIDE_ASSETS][1], 600.0)
        self.assert_absent((OUTSIDE_LIABS, CHECK), instance)

    def test_s3_outside_row_netted_to_zero(self):
        """An outside account whose entries net to nothing has no amount: no "0.00" row."""
        self.post(datetime.date(2026, 3, 1), self.outside, self.bank, 600)
        self.post(datetime.date(2026, 3, 2), self.bank, self.outside, 600)
        for show_all in (False, True):
            instance = self.run_wizard("balance", show_all_lines=show_all)._tr_instance()
            self.assert_absent((OUTSIDE_ASSETS, CHECK), instance)

    def test_s3_check_row_when_the_sides_differ(self):
        """An account in class 8 is on no line: assets and liabilities differ by its amount and
        the check row says so."""
        self.post(datetime.date(2026, 3, 1), self.stray, self.bank, 250)
        instance = self.run_wizard("balance")._tr_instance()
        screen = self.screen(instance)
        self.assertEqual(screen[CHECK], [None, -250.0])
        self.assertEqual(screen["TOTAL ASSETS"], [None, 10750.0])
        self.assertEqual(screen["TOTAL LIABILITIES AND EQUITY"], [None, 11000.0])
        self.assertIn(CHECK, self.pdf_html(instance))
        self.assertEqual(self.xlsx_by_label(instance)[CHECK][1], -250.0)


# every line of the income statement: (kpi, account, income?) in the communiqué's order
IS_LINES = [
    ("a600", "600", True), ("a601", "601", True), ("a602", "602", True),
    ("a610", "610", False), ("a611", "611", False), ("a612", "612", False),
    ("a620", "620", False), ("a621", "621", False), ("a622", "622", False),
    ("a623", "623", False),
    ("a630", "630", False), ("a631", "631", False), ("a632", "632", False),
    ("a640", "640", True), ("a641", "641", True), ("a642", "642", True), ("a643", "643", True),
    ("a644", "644", True), ("a645", "645", True), ("a646", "646", True), ("a647", "647", True),
    ("a648", "648", True), ("a649", "649", True),
    ("a653", "653", False), ("a654", "654", False), ("a655", "655", False),
    ("a656", "656", False), ("a657", "657", False), ("a658", "658", False),
    ("a659", "659", False),
    ("a660", "660", False), ("a661", "661", False),
    ("a671", "671", True), ("a679", "679", True),
    ("a680", "680", False), ("a681", "681", False), ("a689", "689", False),
    ("g69", "691", False),
]


@tagged("post_install", "-at_install")
class TestTrReviewAmounts(TrOutputMixin, TrStatementsCase):
    """S4: amounts pinned line by line.

    2026 (up to 30.06.2026): one entry per income statement line, against the bank, the n-th
    line of IS_LINES for 3,000 + 10 n (income) or 1,000 + 10 n (deduction, expense); the result
    closing on 30.06.2026 (6 to 690, 690 and 691 to 692, 692 to 590), left out. 2025: 600 7,000
    and 632 1,000 before 30.06.2025, 600 999 after it (outside the previous span of the income
    statement)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.post(datetime.date(2025, 1, 5), cls.bank, "tr500", 100000)
        cls.post(datetime.date(2025, 3, 1), cls.bank, "tr600", 7000)
        cls.post(datetime.date(2025, 4, 1), "tr632", cls.bank, 1000)
        cls.post(datetime.date(2025, 8, 1), cls.bank, "tr600", 999)
        cls.amounts = {}
        for index, (kpi, code, income) in enumerate(IS_LINES):
            amount = (3000.0 if income else 1000.0) + 10 * index
            cls.amounts[kpi] = amount if income else -amount
            if income:
                cls.post(datetime.date(2026, 2, 1), cls.bank, f"tr{code}", amount)
            else:
                cls.post(datetime.date(2026, 2, 1), f"tr{code}", cls.bank, amount)
        result = sum(cls.amounts.values())
        before_tax = result - cls.amounts["g69"]
        # 6 to 690 (all but 691), 690 and 691 to 692, 692 to 590
        to_690 = [(f"tr{code}", amt if amt > 0 else 0, -amt if amt < 0 else 0)
                  for (kpi, code, _income), amt in
                  ((line, cls.amounts[line[0]]) for line in IS_LINES) if code != "691"]
        to_690.append(("tr690", 0, before_tax) if before_tax > 0 else ("tr690", -before_tax, 0))
        cls.post(END, None, None, None, lines=cls.lines(*to_690))
        cls.post(END, None, None, None, lines=cls.lines(
            ("tr690", before_tax, 0), ("tr691", 0, -cls.amounts["g69"]), ("tr692", 0, result)))
        cls.post(END, "tr692", "tr590", result)
        cls.result = result

    def test_s4_every_income_statement_line(self):
        inc = self.values("income")
        cur = {name: v[1] for name, v in inc.items()}
        for kpi, _code, income in IS_LINES:
            self.assertEqual(cur[kpi], self.amounts[kpi], kpi)
            self.assertEqual(cur[kpi] > 0, income, f"{kpi}: sign")
        a = self.amounts

        def total(*names):
            return round(sum(a[n] for n in names), 2)

        self.assertEqual(cur["g60"], total("a600", "a601", "a602"))
        self.assertEqual(cur["g61"], total("a610", "a611", "a612"))
        self.assertEqual(cur["net_sales"], total("a600", "a601", "a602", "a610", "a611", "a612"))
        self.assertEqual(cur["g62"], total("a620", "a621", "a622", "a623"))
        self.assertEqual(cur["gross_profit"], round(cur["net_sales"] + cur["g62"], 2))
        self.assertEqual(cur["g63"], total("a630", "a631", "a632"))
        self.assertEqual(cur["operating_profit"], round(cur["gross_profit"] + cur["g63"], 2))
        self.assertEqual(cur["g64"], total(*(f"a64{d}" for d in range(10))))
        self.assertEqual(cur["g65"], total(*(f"a65{d}" for d in range(3, 10))))
        self.assertEqual(cur["g66"], total("a660", "a661"))
        self.assertEqual(cur["ordinary_profit"],
                         round(cur["operating_profit"] + cur["g64"] + cur["g65"] + cur["g66"], 2))
        self.assertEqual(cur["g67"], total("a671", "a679"))
        self.assertEqual(cur["g68"], total("a680", "a681", "a689"))
        self.assertIsNone(cur["is_outside"])
        self.assertEqual(cur["period_profit"],
                         round(cur["ordinary_profit"] + cur["g67"] + cur["g68"], 2))
        self.assertEqual(cur["net_profit"], round(self.result, 2))
        self.assertEqual(cur["net_profit"], round(cur["period_profit"] + cur["g69"], 2))
        # the closing to 590 is the same result on the balance sheet
        self.assertEqual(self.current("balance")["a590"], round(self.result, 2))

    def test_s4_previous_column(self):
        inc = self.values("income")
        prev = {name: v[0] for name, v in inc.items()}
        self.assertEqual(prev["a600"], 7000.0, "the 999 of 01.08.2025 is after 30.06.2025")
        self.assertEqual(prev["a632"], -1000.0)
        self.assertEqual(prev["net_profit"], 6000.0)
        self.assertIsNone(prev["a601"])
        self.assertIsNone(prev["g69"])
        bs = self.values("balance")
        self.assertEqual(bs["a590"][0], 6999.0, "the whole of 2025 on the balance sheet")
        self.assertEqual(bs["a102"][0], 100000.0 + 7000.0 - 1000.0 + 999.0)

    def test_s4_headings_and_previous_column_in_pdf_and_xlsx(self):
        self.assertEqual(self.env.user.lang or "en_US", "en_US")
        cases = {
            "income": ("Previous Period (01/01/2025 - 06/30/2025)",
                       "Current Period (01/01/2026 - 06/30/2026)",
                       "1. Domestic Sales", 7000.0, self.amounts["a600"]),
            "balance": ("Previous Period (12/31/2025)", "Current Period (06/30/2026)",
                        "1. Net Profit for the Period", 6999.0, round(self.result, 2)),
        }
        for statement, (head_prev, head_cur, label, val_prev, val_cur) in cases.items():
            instance = self.run_wizard(statement)._tr_instance()
            html = self.pdf_html(instance)
            self.assertIn(head_prev, html, statement)
            self.assertIn(head_cur, html, statement)
            self.assertLess(html.index(head_prev), html.index(head_cur), statement)
            row_at = html.index(label)
            self.assertLess(html.index(f"{val_prev:,.2f}", row_at),
                            html.index(f"{val_cur:,.2f}", row_at), statement)
            rows = self.xlsx_rows(instance)
            header = next(row for row in rows if row and row[1] == head_prev)
            self.assertEqual(header[1:3], [head_prev, head_cur], statement)
            body = {str(row[0]).strip(): row[1:3] for row in rows if row and row[0]}
            self.assertEqual(body[label], [val_prev, val_cur], statement)


# (receivable ledger, payable ledger) of the pairs split by the side of the balance
PAIRS = [("131", "331"), ("132", "332"), ("133", "333"), ("135", "335"), ("136", "336")]


@tagged("post_install", "-at_install")
class TestTrReviewWrongSide(TrStatementsCase):
    """S4: each receivable/payable pair in both directions. For the n-th pair on 30.06.2026:
    a sub-account of the receivable with its normal debit balance 1,000 n; the receivable ledger
    itself with a credit balance 100 n (shows as a payable); a sub-account of the payable with
    its normal credit balance 2,000 n; the payable ledger itself with a debit balance 10 n (shows
    as a receivable)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.post(datetime.date(2026, 1, 2), cls.bank, "tr500", 100000)
        for n, (rec, pay) in enumerate(PAIRS, start=1):
            rec_sub = cls.env["account.account"].create(
                {"code": f"{rec}0001", "name": f"{rec} sub", "account_type": "asset_current",
                 "company_ids": [Command.link(cls.company.id)]})
            pay_sub = cls.env["account.account"].create(
                {"code": f"{pay}0001", "name": f"{pay} sub", "account_type": "liability_current",
                 "company_ids": [Command.link(cls.company.id)]})
            cls.post(END, rec_sub, cls.bank, 1000 * n)
            cls.post(END, cls.bank, f"tr{rec}", 100 * n)
            cls.post(END, cls.bank, pay_sub, 2000 * n)
            cls.post(END, f"tr{pay}", cls.bank, 10 * n)

    def test_s4_wrong_side_pairs_both_directions(self):
        cur = self.current("balance")
        for n, (rec, pay) in enumerate(PAIRS, start=1):
            self.assertEqual(cur[f"a{rec}"], 1000.0 * n + 10 * n, f"{rec} debit + {pay} debit")
            self.assertEqual(cur[f"a{pay}"], 2000.0 * n + 100 * n, f"{pay} credit + {rec} credit")
        self.assertEqual(cur["g13"], sum(1010.0 * n for n in range(1, 6)))
        self.assertEqual(cur["total_assets"], cur["total_liabs"])
        self.assertIsNone(cur["check"])

    def test_s4_wrong_side_alone(self):
        """Only the wrong-side balance: the other line stays empty, then the reverse."""
        vals = self.current("balance", datetime.date(2026, 6, 29))
        for rec, pay in PAIRS:
            self.assertIsNone(vals[f"a{rec}"])
            self.assertIsNone(vals[f"a{pay}"])
        self.post(datetime.date(2026, 6, 29), self.bank, "tr131", 77)
        vals = self.current("balance", datetime.date(2026, 6, 29))
        self.assertIsNone(vals["a131"])
        self.assertEqual(vals["a331"], 77.0)
        self.post(datetime.date(2026, 6, 29), "tr331", self.bank, 177)
        vals = self.current("balance", datetime.date(2026, 6, 29))
        self.assertEqual(vals["a131"], 177.0, "331's debit; 131's own credit stays on 331")
        self.assertEqual(vals["a331"], 77.0)
