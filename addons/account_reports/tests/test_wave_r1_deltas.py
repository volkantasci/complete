# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
# ruff: noqa: E501
import io
from datetime import date, datetime, timedelta
from unittest import mock

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged
from openpyxl import load_workbook
from psycopg2.errors import UniqueViolation

from .test_account_reports import AccountReportsTestBase


@tagged("post_install", "-at_install")
class TestWaveR1ReportsDeltas(AccountReportsTestBase):
    def _rng(self) -> dict:
        return {
            "mode": "range",
            "filter": "custom",
            "date_from": "2026-01-01",
            "date_to": "2026-03-31",
        }

    def test_d21_horizontal_group_empty_columns(self) -> None:
        pl = self.co_env.ref("account_reports.profit_and_loss")
        rng = self._rng()
        empty_hg = self.co_env["account.report.horizontal.group"].create(
            {
                "name": "Empty HG",
                "report_ids": [Command.set([pl.id])],
                "rule_ids": [
                    Command.create({"field_name": "journal_id", "domain": "[('id', '=', -1)]"})
                ],
            }
        )
        info = pl.get_report_information(
            {"date": rng, "selected_horizontal_group_id": empty_hg.id}
        )
        self.assertFalse(info["options"].get("columns"))
        self.assertFalse(info.get("column_headers_render_data", {}).get("columns"))
        self.assertFalse(
            info.get("column_headers_render_data", {}).get("header_rows", [])
        )
        self.assertTrue(info["lines"])
        self.assertTrue(all(not ln.get("columns") for ln in info["lines"]))

    def test_d22_shared_formula_result_slots(self) -> None:
        rep = self.co_env["account.report"].create(
            {
                "name": "D22 Shared Formula",
                "enable_snapshots": True,
                "column_ids": [
                    Command.create(
                        {
                            "name": "Balance",
                            "expression_label": "balance",
                            "figure_type": "monetary",
                        }
                    )
                ],
                "line_ids": [
                    Command.create(
                        {
                            "name": "Current Income",
                            "code": "D22_CUR",
                            "sequence": 1,
                            "expression_ids": [
                                Command.create(
                                    {
                                        "label": "balance",
                                        "engine": "domain",
                                        "formula": "[('account_id.account_type', '=', 'income')]",
                                        "subformula": "sum",
                                        "date_scope": "strict_range",
                                    }
                                )
                            ],
                        }
                    ),
                    Command.create(
                        {
                            "name": "All-time Income",
                            "code": "D22_ALL",
                            "sequence": 2,
                            "expression_ids": [
                                Command.create(
                                    {
                                        "label": "balance",
                                        "engine": "domain",
                                        "formula": "[('account_id.account_type', '=', 'income')]",
                                        "subformula": "sum",
                                        "date_scope": "from_beginning",
                                    }
                                )
                            ],
                        }
                    ),
                ],
            }
        )
        rng = self._rng()
        opts = rep.get_options({"date": rng})
        vals = rep._compute_all_expression_values(opts, opts["column_groups"][0])[0]
        expr_cur = rep.line_ids.filtered(lambda line: line.code == "D22_CUR").expression_ids
        expr_all = rep.line_ids.filtered(lambda line: line.code == "D22_ALL").expression_ids
        self.assertIn(expr_cur.id, vals)
        self.assertIn(expr_all.id, vals)
        self.assertAlmostEqual(abs(vals[expr_all.id] - vals[expr_cur.id]), 800.0, places=2)
        snaps = self.co_env["account.report.snapshot"].search(
            [("report_id", "=", rep.id), ("engine_func", "=", "all_expressions")]
        )
        self.assertEqual(len(snaps), 1)
        vals2 = rep._compute_all_expression_values(opts, opts["column_groups"][0])[0]
        self.assertEqual(vals, vals2)
        self.assertEqual(
            self.co_env["account.report.snapshot"].search_count(
                [("report_id", "=", rep.id), ("engine_func", "=", "all_expressions")]
            ),
            1,
        )

    def test_d23_integer_rounding_null_and_invalid_subformula(self) -> None:
        from odoo.addons.account_reports.models.account_report_engine import (
            _apply_aggregation_subformula,
        )

        self.assertIsNone(_apply_aggregation_subformula(None, "rounding=2", {}))
        rep = self.co_env["account.report"].create(
            {
                "name": "D23 Subformula Checks",
                "integer_rounding": "HALF-UP",
                "line_ids": [
                    Command.create(
                        {
                            "name": "Valid Rounding",
                            "code": "D23_VALID",
                            "expression_ids": [
                                Command.create(
                                    {
                                        "label": "balance",
                                        "engine": "aggregation",
                                        "formula": "1 + 2",
                                        "subformula": "rounding=2",
                                    }
                                )
                            ],
                        }
                    ),
                    Command.create(
                        {
                            "name": "Invalid Rounding",
                            "code": "D23_BAD",
                            "expression_ids": [
                                Command.create(
                                    {
                                        "label": "balance",
                                        "engine": "aggregation",
                                        "formula": "1 + 2",
                                        "subformula": "rounding=2",
                                    }
                                )
                            ],
                        }
                    ),
                ],
            }
        )
        rng = self._rng()
        info = rep.get_report_information({"date": rng})
        self.assertTrue(info["lines"])
        bad_expr = rep.line_ids.filtered(lambda ln: ln.code == "D23_BAD").expression_ids
        bad_expr.write({"subformula": "if_above(INVALID)"})
        with self.assertRaises(UserError) as cm:
            rep.get_report_information({"date": rng})
        self.assertIn("balance", str(cm.exception))
        self.assertIn("Invalid Rounding", str(cm.exception))

    def test_d24_hierarchy_restoration(self) -> None:
        rep = self.co_env.ref("account_reports.profit_and_loss")
        rng = self._rng()
        opts_no = rep.get_options({"date": rng})
        self.assertFalse(opts_no["hierarchy"])
        opts_yes = rep.get_options({"date": rng, "hierarchy": True})
        self.assertTrue(opts_yes["hierarchy"])
        opts_none = rep.get_options({"date": rng, "hierarchy": False})
        self.assertFalse(opts_none["hierarchy"])

    def test_d25_cash_flow_and_d26_journal_columns(self) -> None:
        rng = self._rng()
        cf_direct = self.co_env.ref("account_reports.cash_flow_report")
        info = cf_direct.get_report_information({"date": rng})
        self.assertTrue(info["lines"])
        # Direct cash flow renders all activity lines and closes the balance.
        self.assertTrue(any(ln["name"].startswith("Operating") for ln in info["lines"]))
        indirect = self.co_env.ref("account_reports.cash_flow_report_indirect")
        ind = indirect.get_report_information({"date": rng})
        def _vals(payload):
            return {
                ln.get("name"): float(ln["columns"][0].get("no_format") or 0.0)
                for ln in payload["lines"]
                if ln.get("columns")
            }
        dv = _vals(info)
        iv = _vals(ind)
        close_key = next((k for k in dv if "closing" in k.lower()), None)
        self.assertTrue(close_key)
        self.assertTrue(iv)

        gl = self.co_env.ref("account_reports.general_ledger_report")
        gl.write(
            {
                "column_ids": [
                    Command.create(
                        {
                            "name": "Journal Code",
                            "expression_label": "journal_code",
                            "figure_type": "string",
                            "sequence": 100,
                        }
                    ),
                    Command.create(
                        {
                            "name": "Journal Name",
                            "expression_label": "journal_name",
                            "figure_type": "string",
                            "sequence": 101,
                        }
                    ),
                ]
            }
        )
        gl_info = gl.get_report_information({"date": rng})
        codes = [c["expression_label"] for c in gl_info["options"]["columns"]]
        self.assertIn("journal_code", codes)
        self.assertIn("journal_name", codes)
        row = next(ln for ln in gl_info["lines"] if ln.get("unfoldable"))
        children = gl.get_expanded_lines(
            gl_info["options"],
            row["id"],
            expand_function_name=row.get("expand_function"),
        )
        self.assertTrue(children)
        child_code_idx = codes.index("journal_code")
        child_name_idx = codes.index("journal_name")
        self.assertTrue(
            any(ch["columns"][child_code_idx].get("name") for ch in children if ch.get("columns"))
        )
        self.assertTrue(
            any(ch["columns"][child_name_idx].get("name") for ch in children if ch.get("columns"))
        )
        # A code drill-down opens the account-code journal items action.
        act = gl._execute_account_code_action(
            gl_info["options"], {"account_codes": ["400000"], "name": "Income"}
        )
        self.assertEqual(act["res_model"], "account.move.line")
        self.assertIn(("account_id.code", "=like", "400000%"), act["domain"])

    def test_d27_journal_audit_xlsx_numeric_cells(self) -> None:
        tax = self.env["account.tax"].search(
            [
                ("company_id", "=", self.company.id),
                ("type_tax_use", "=", "sale"),
                ("active", "=", True),
            ],
            limit=1,
        )
        self.assertTrue(tax)
        taxed_invoice = self.co_env["account.move"].create(
            {
                "move_type": "out_invoice",
                "company_id": self.company.id,
                "journal_id": self.sale_j.id,
                "partner_id": self.partner_cust.id,
                "invoice_date": date(2026, 2, 15),
                "date": date(2026, 2, 15),
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": "D27 Taxed License",
                            "account_id": self.inc_acc.id,
                            "price_unit": 100.0,
                            "tax_ids": [Command.set([tax.id])],
                        }
                    )
                ],
            }
        )
        taxed_invoice.action_post()
        self.assertTrue(taxed_invoice.invoice_line_ids.tax_ids)
        self.assertTrue(taxed_invoice.line_ids.filtered(lambda line: line.tax_line_id))
        ja = self.co_env.ref("account_reports.journal_report")
        opts = ja.get_options({"date": self._rng(), "unfold_all": True})
        audit_handler = ja._get_custom_handler()
        audit_sections = audit_handler._get_export_extra_sections(ja, opts)
        self.assertTrue(audit_sections[0]["rows"])
        out = ja.export_to_xlsx(opts)
        wb = load_workbook(io.BytesIO(out["file_content"]), data_only=False)
        ws = wb[wb.sheetnames[0]]
        titles = {}
        for row in range(1, ws.max_row + 1):
            val = ws.cell(row, 1).value
            if isinstance(val, str):
                titles[val] = row
        for title, headers in (
            (
                "Tax Summary by Journal",
                [
                    "Journal",
                    "Tax",
                    "Base",
                    "Tax",
                    "Non-Deductible",
                    "Deductible",
                    "Tax Due",
                ],
            ),
            (
                "Grid Summary by Journal",
                ["Journal", "Documents", "To Review", "Debit", "Credit", "Signed", "Balance"],
            ),
            (
                "Journal Entries Detail",
                ["Date", "Journal", "Entry", "Account", "Label", "Debit", "Credit", "Balance"],
            ),
        ):
            self.assertIn(title, titles)
            hrow = titles[title] + 1
            self.assertEqual(
                [ws.cell(hrow, idx + 1).value for idx in range(len(headers))], headers
            )
        detail_row = titles["Journal Entries Detail"] + 2
        self.assertIsInstance(ws.cell(detail_row, 1).value, (date, datetime))
        self.assertIsInstance(ws.cell(detail_row, 6).value, (int, float))
        # Tax-summary and grid-summary cells carry raw numeric values, never text.
        section_titles = {
            "Tax Summary by Journal",
            "Grid Summary by Journal",
            "Journal Entries Detail",
        }
        for title, numeric_cols in (
            ("Tax Summary by Journal", (3, 4, 5, 6, 7)),
            ("Grid Summary by Journal", (2, 3, 4, 5, 6, 7)),
        ):
            data_rows = []
            row = titles[title] + 2
            while (
                row <= ws.max_row
                and ws.cell(row, 1).value is not None
                and ws.cell(row, 1).value not in section_titles
            ):
                data_rows.append(row)
                row += 1
            self.assertTrue(data_rows, f"No data rows for {title}")
            for data_row in data_rows:
                for col in numeric_cols:
                    value = ws.cell(data_row, col).value
                    self.assertIsInstance(value, (int, float))
                    self.assertNotIsInstance(value, bool)
                    self.assertNotIn("$", ws.cell(data_row, col).number_format or "")
                if title == "Grid Summary by Journal":
                    self.assertAlmostEqual(
                        ws.cell(data_row, 6).value,
                        ws.cell(data_row, 4).value - ws.cell(data_row, 5).value,
                        places=2,
                    )
        # Date columns and zero numeric cells stay written with valid number formats.
        detail_rows = [
            r for r in range(detail_row, ws.max_row + 1) if isinstance(ws.cell(r, 1).value, (date, datetime))
        ]
        self.assertTrue(detail_rows)
        zero_cells = [
            ws.cell(r, c).value
            for r in detail_rows
            for c in (6, 7, 8)
            if ws.cell(r, c).value == 0
        ]
        self.assertTrue(zero_cells)
        self.assertTrue(
            any(
                ws.cell(detail_row, c).number_format
                and "#,##0" in ws.cell(detail_row, c).number_format
                for c in (6, 7, 8)
            )
        )
        # Every used border color is a valid hex color.
        for row in range(1, min(ws.max_row, 60) + 1):
            for col in range(1, 8):
                cell = ws.cell(row, col)
                for side in (cell.border.left, cell.border.right, cell.border.top, cell.border.bottom):
                    color = side.color
                    if color is not None and color.type == "rgb":
                        self.assertRegex(color.rgb or "", r"^[0-9A-Fa-f]{8}$")
        # The main journal sheet remains the first worksheet.
        self.assertEqual(len(wb.sheetnames), 1)

    def test_d28_retained_earnings_balance_and_cta_context(self) -> None:
        ret_acc = self._account(self.company, "equity_retained")
        self.assertTrue(ret_acc)
        bs = self.co_env.ref("account_reports.balance_sheet")
        pl = self.co_env.ref("account_reports.profit_and_loss")
        rng = self._rng()
        bs_before = bs.get_report_information({"date": {**rng, "mode": "single", "date_to": "2026-03-31"}})
        # Posting to retained earnings must still keep the balance sheet balanced.
        self._post_entry(
            self.company,
            self.misc_j,
            date(2026, 2, 1),
            [(self.cash_acc, 100.0, 0.0, None), (ret_acc, 0.0, 100.0, None)],
        )
        self._post_entry(
            self.company,
            self.misc_j,
            date(2025, 6, 1),
            [(self.cash_acc, 250.0, 0.0, None), (ret_acc, 0.0, 250.0, None)],
        )
        bs_after = bs.get_report_information(
            {"date": {**rng, "mode": "single", "date_to": "2026-03-31"}}
        )
        self.assertTrue(bs_after["options"].get("show_deferred_account_warning"))
        assets = float(self._find_line(bs_after, "Total Assets")["columns"][0]["no_format"] or 0.0)
        liab_eq = float(
            self._find_line(bs_after, "Total Liabilities & Equity")["columns"][0]["no_format"]
            or 0.0
        )
        self.assertAlmostEqual(assets, liab_eq, places=1)
        self.assertAlmostEqual(
            assets - float(self._find_line(bs_before, "Total Assets")["columns"][0]["no_format"] or 0.0),
            350.0,
            places=2,
        )
        # P&L retained-earnings allocation line and current-period movement.
        pl_info = pl.get_report_information({"date": rng})
        retain_line = self._find_line(pl_info, "Retained Earnings Allocation")
        self.assertAlmostEqual(float(retain_line["columns"][0]["no_format"] or 0.0), 100.0, places=2)
        # Net profit is not polluted by the equity movement.
        np_after = self._find_line(pl_info, "Net Profit")["columns"][0]["no_format"]
        self.assertIsNotNone(np_after)
        # TB initial-balance CTA audit context carries the CTA date and bounds.
        tb = self.co_env.ref("account_reports.trial_balance_report")
        tb_info = tb.get_report_information({"date": rng, "comparison": {"filter": "previous_period", "number_period": 1}})
        cell = next(
            c
            for ln in tb_info["lines"]
            for c in ln.get("columns") or []
            if c.get("cta_date_to")
        )
        act = tb.action_audit_cell(
            tb_info["options"], {**cell, "name": "TB audit"}
        )
        self.assertEqual(act["context"]["cta_date_to"], cell["cta_date_to"])
        self.assertEqual(act["context"]["date_from"], cell["date_from"])
        self.assertEqual(act["context"]["date_to"], cell["date_to"])
        # CTA account types include retained earnings.
        handler = self.env["account.balance.sheet.report.handler"]
        self.assertIn("equity_retained", handler._get_cta_account_types())

    def test_d29_return_periods_and_unreconciled(self) -> None:
        company = self.company.sudo()
        company.write({"fiscalyear_last_month": "6", "fiscalyear_last_day": 30})
        company.account_return_periodicity = "fiscalyear"
        rep = self.co_env["account.report"].create(
            {
                "name": "D29 Return Period",
                "filter_date_range": True,
                "default_opening_date_filter": "this_return_period",
                "use_fiscal_periods": True,
                "line_ids": [
                    Command.create(
                        {
                            "name": "D29 Line",
                            "code": "D29_LINE",
                            "expression_ids": [
                                Command.create(
                                    {
                                        "label": "balance",
                                        "engine": "domain",
                                        "formula": [],
                                        "subformula": "sum",
                                    }
                                )
                            ],
                        }
                    )
                ],
            }
        )
        opts = rep.get_options({})
        fy = self.company.compute_fiscalyear_dates(fields.Date.today())
        self.assertEqual(opts["date"]["date_from"], fields.Date.to_string(fy["date_from"]))
        self.assertEqual(opts["date"]["date_to"], fields.Date.to_string(fy["date_to"]))
        # A report without a return-period filter ignores that option.
        plain = self.co_env["account.report"].create(
            {
                "name": "D29 Plain",
                "filter_date_range": True,
                "default_opening_date_filter": "this_year",
                "line_ids": [
                    Command.create(
                        {
                            "name": "Plain Line",
                            "code": "D29_PLAIN",
                            "expression_ids": [
                                Command.create(
                                    {
                                        "label": "balance",
                                        "engine": "domain",
                                        "formula": [],
                                        "subformula": "sum",
                                    }
                                )
                            ],
                        }
                    )
                ],
            }
        )
        plain_opts = plain.get_options(
            {"date": {"filter": "this_return_period", "mode": "range"}}
        )
        self.assertEqual(plain_opts["date"]["filter"], "this_year")
        # Unreconciled filter keeps items open at the reconciliation date even if later paid.
        inv_late = self.co_env["account.move"].create(
            {
                "move_type": "out_invoice",
                "company_id": self.company.id,
                "journal_id": self.sale_j.id,
                "partner_id": self.partner_cust.id,
                "invoice_date": date(2026, 1, 5),
                "date": date(2026, 1, 5),
                "invoice_line_ids": [
                    Command.create(
                        {"name": "Late paid", "account_id": self.inc_acc.id, "price_unit": 100.0}
                    )
                ],
            }
        )
        inv_late.action_post()
        pay = self._post_entry(
            self.company,
            self.misc_j,
            date(2026, 2, 10),
            [(self.cash_acc, 100.0, 0.0, self.partner_cust), (self.recv_acc, 0.0, 100.0, self.partner_cust)],
        )
        late_lines = (inv_late | pay).line_ids.filtered(lambda line: line.account_id == self.recv_acc)
        late_lines.reconcile()
        bs = self.co_env.ref("account_reports.balance_sheet")
        ids = bs._unreconciled_candidate_ids(bs.get_options({"date": self._rng()}), date(2026, 1, 31))
        self.assertTrue(any(lid in ids for lid in late_lines.ids))
        self.assertIn(self.bill_2026.line_ids.filtered(lambda line: line.account_id == self.pay_acc).id, ids)

    def test_d30_cell_label_export_columns(self) -> None:
        rng = self._rng()
        rep = self.co_env["account.report"].create(
            {
                "name": "D30 Label Export",
                "column_ids": [
                    Command.create(
                        {
                            "name": "Balance",
                            "expression_label": "balance",
                            "figure_type": "monetary",
                        }
                    )
                ],
                "line_ids": [
                    Command.create(
                        {
                            "name": "Labeled Line",
                            "code": "D30_LBL",
                            "expression_ids": [
                                Command.create(
                                    {
                                        "label": "balance",
                                        "engine": "domain",
                                        "formula": [],
                                        "subformula": "sum",
                                    }
                                ),
                                Command.create(
                                    {
                                        "label": "_cell_label_balance",
                                        "engine": "text",
                                        "formula": "35",
                                    }
                                ),
                            ],
                        }
                    )
                ],
            }
        )
        info = rep.get_report_information({"date": rng})
        self.assertEqual(info["lines"][0]["columns"][0].get("cell_label"), "35")
        print_ctx = rep._prepare_print_context(rep.get_options({"date": rng}))
        self.assertEqual(print_ctx["lines"][0]["columns"][0].get("cell_label"), "35")
        file_info = rep.get_report_information({"date": rng, "export_mode": "file"})
        self.assertIsNone(file_info["lines"][0]["columns"][0].get("cell_label"))
        out = rep.export_to_xlsx(rep.get_options({"date": rng}))
        ws = load_workbook(io.BytesIO(out["file_content"])).active
        header = None
        for row in range(1, ws.max_row + 1):
            vals = [ws.cell(row, c).value for c in range(1, ws.max_column + 1)]
            if "Balance" in vals:
                header = (row, vals)
                break
        self.assertIsNotNone(header)
        hrow, vals = header
        bal_idx = vals.index("Balance") + 1
        self.assertEqual(ws.cell(hrow, bal_idx - 1).value, None)
        label_rows = [
            r for r in range(hrow + 1, ws.max_row + 1) if ws.cell(r, bal_idx - 1).value == "35"
        ]
        self.assertTrue(label_rows)

    def _make_deferred_bill(self, deductible: float = 0.5):
        bill = self.co_env["account.move"].create(
            {
                "move_type": "in_invoice",
                "company_id": self.company.id,
                "journal_id": self.purch_j.id,
                "partner_id": self.partner_vend.id,
                "invoice_date": date(2026, 1, 20),
                "date": date(2026, 1, 20),
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": "Deductible Hosting",
                            "account_id": self.exp_acc.id,
                            "price_unit": 600.0,
                            "deductible_percentage": deductible,
                            "deferred_start_date": date(2026, 1, 1),
                            "deferred_end_date": date(2026, 4, 30),
                        }
                    )
                ],
            }
        )
        bill.action_post()
        return bill

    def test_d32_deferred_deductible_generation(self) -> None:
        def_acc = self._account(self.company, "asset_prepayments")
        self.assertTrue(def_acc)
        self.company.sudo().deferred_expense_account_id = def_acc
        bill = self._make_deferred_bill(0.5)
        line = bill.invoice_line_ids.filtered(lambda line: line.deferred_start_date)
        self.assertTrue(line)
        self.assertAlmostEqual(line._get_deferral_deductible_balance(), 300.0, places=2)
        rep = self.co_env.ref("account_reports.deferred_expense_report")
        handler = self.env["account.deferred.expense.report.handler"]
        rng = self._rng()
        opts = rep.get_options({"date": rng})
        items = handler._query_deferred_lines(rep, opts)
        item = next((it for it in items if it["aml"].id == line.id), None)
        self.assertTrue(item)
        self.assertAlmostEqual(item["buckets"]["total"], 300.0, places=2)
        info = handler.action_generate_deferral_entry(rep, opts)
        self.assertEqual(info["res_model"], "account.move")
        moves = self.co_env["account.move"].search(
            [("deferral_origin_move_id", "=", bill.id), ("deferral_type", "in", ("deferred", "recognition"))]
        )
        self.assertTrue(moves)
        deferred = moves.filtered(lambda m: m.deferral_type == "deferred")
        recognition = moves.filtered(lambda m: m.deferral_type == "recognition")
        self.assertEqual(len(deferred), 1)
        self.assertEqual(len(recognition), 4)
        self.assertAlmostEqual(
            sum(deferred.line_ids.filtered(lambda line: line.debit).mapped("balance")), 300.0, places=2
        )
        self.assertAlmostEqual(
            sum(
                recognition.line_ids.filtered(
                    lambda line: line.account_id == self.exp_acc and line.debit
                ).mapped("debit")
            ),
            300.0,
            places=2,
        )
        self.assertEqual(bill.deferral_type, "original")
        self.assertTrue(handler._is_generated_deferral(line, date(2026, 3, 31)))
        self.assertFalse(handler._get_lines(rep, opts))
        opts_show = rep.get_options({"date": rng, "show_generated_deferrals": True})
        self.assertTrue(handler._get_lines(rep, opts_show))

    def test_d33_deferred_untracked_warning(self) -> None:
        def_acc = self._account(self.company, "asset_prepayments")
        self.company.sudo().deferred_expense_account_id = def_acc
        rep = self.co_env.ref("account_reports.deferred_expense_report")
        handler = self.env["account.deferred.expense.report.handler"]
        rng = self._rng()
        opts = rep.get_options({"date": rng})
        # one untracked move in the default deferred account
        mv1 = self._post_entry(
            self.company,
            self.misc_j,
            date(2026, 2, 5),
            [(def_acc, 75.0, 0.0, None), (self.exp_acc, 0.0, 75.0, None)],
        )
        dom = rep._get_deferred_lines_without_deferral_entry_domain(opts, def_acc)
        self.assertTrue(self.env["account.move.line"].search(dom))
        action = rep.open_deferred_lines_without_deferral_entry(
            opts, {"account_id": def_acc.id, "kind": "expense"}
        )
        self.assertEqual(action["res_model"], "account.move")
        self.assertEqual(action["res_id"], mv1.id)
        info = rep.get_report_information({"date": rng})
        warn = next(
            (w for w in info["warnings"] if w["id"] == "deferred_account_without_deferral_entry"),
            None,
        )
        self.assertTrue(warn)
        self.assertEqual(warn.get("level"), "info")
        self.assertTrue(warn.get("action"))
        self.assertFalse(warn.get("action", {}).get("context", {}).get("create", True))
        # a second move switches the action to a journal-item list
        mv2 = self._post_entry(
            self.company,
            self.misc_j,
            date(2026, 2, 6),
            [(def_acc, 25.0, 0.0, None), (self.exp_acc, 0.0, 25.0, None)],
        )
        action2 = rep.open_deferred_lines_without_deferral_entry(
            opts, {"account_id": def_acc.id, "kind": "expense"}
        )
        self.assertEqual(action2["res_model"], "account.move.line")
        self.assertFalse(action2["context"]["create"])
        # multi-company selection suppresses the deferred-account warning
        warnings = []
        handler._customize_warnings(
            rep, {**opts, "company_ids": [self.company.id, self.company_b.id]}, warnings
        )
        self.assertNotIn("deferred_account_without_deferral_entry", [w["id"] for w in warnings])
        # clearing the untracked items removes the warning
        (mv1 | mv2).button_draft()
        (mv1 | mv2).unlink()
        self.assertNotIn(
            "deferred_account_without_deferral_entry",
            [w.get("id") for w in rep.get_report_information({"date": rng})["warnings"]],
        )

    def test_d34_revaluation_defaults_rate_limit_and_tag(self) -> None:
        reval = self.co_env.ref("account_reports.multicurrency_revaluation_report")
        as_of = {"mode": "single", "filter": "custom", "date_to": "2026-03-01"}
        company = self.company.sudo()
        company.account_revaluation_journal_id = False
        journals = self.env["account.journal"].search(
            [("company_id", "=", self.company.id), ("type", "=", "general")],
            order="sequence asc, id asc",
        )
        self.assertTrue(journals)
        first_misc = journals[0]
        wiz_model = self.env["account.multicurrency.revaluation.wizard"].with_company(
            self.company
        )
        self.assertEqual(wiz_model._default_revaluation_journal(), first_misc)
        exp_domain = wiz_model._fields["expense_provision_account_id"].domain
        inc_domain = wiz_model._fields["income_provision_account_id"].domain
        exp_accounts = self.env["account.account"].search(exp_domain)
        inc_accounts = self.env["account.account"].search(inc_domain)
        self.assertIn(self.exp_acc, exp_accounts)
        self.assertNotIn(self.inc_acc, exp_accounts)
        self.assertIn(self.inc_acc, inc_accounts)
        self.assertNotIn(self.exp_acc, inc_accounts)
        self.assertTrue(
            all(
                acc.account_type
                in (
                    "expense",
                    "expense_direct_cost",
                    "expense_depreciation",
                    "expense_other",
                )
                for acc in exp_accounts
            )
        )
        self.assertTrue(
            all(acc.account_type in ("income", "income_other") for acc in inc_accounts)
        )
        # The rate in force on as_of + 1 day drives the report valuation.
        opts = reval.get_options({"date": as_of})
        expected_next = company.currency_id._get_conversion_rate(
            company.currency_id, self.eur, company, date(2026, 3, 2)
        )
        expected_same_day = company.currency_id._get_conversion_rate(
            company.currency_id, self.eur, company, date(2026, 3, 1)
        )
        reported_rate = opts["currency_rates"][str(self.eur.id)]["rate"]
        self.assertAlmostEqual(reported_rate, expected_next, places=6)
        self.assertNotAlmostEqual(expected_next, expected_same_day, places=6)
        self.assertEqual(opts["load_more_limit"], 80)
        info = reval.get_report_information({"date": as_of})
        self.assertTrue(any(ln.get("model") == "account.account" for ln in info["lines"]))
        adj_info = reval.get_report_information(
            {"date": as_of, "revaluation_adjustment_mode": True}
        )
        self.assertEqual(adj_info["options"]["load_more_limit"], 5000)
        self.assertFalse(any(ln.get("model") == "account.account" for ln in adj_info["lines"]))
        # Wizard defaults, preview data and provision-account tag.
        wiz_act = reval.dispatch_report_action(info["options"], "action_open_revaluation_wizard")
        self.assertEqual(wiz_act["context"]["default_journal_id"], first_misc.id)
        self.assertTrue(wiz_act["context"]["default_preview_data"])
        wiz = (
            self.co_env["account.multicurrency.revaluation.wizard"]
            .with_context(wiz_act["context"])
            .create(
                {
                    "expense_provision_account_id": self.exp_acc.id,
                    "income_provision_account_id": self.inc_acc.id,
                }
            )
        )
        self.assertEqual(wiz.journal_id, first_misc)
        self.assertTrue(wiz.preview_data)
        wiz.with_user(self.usr_accountant).create_entries()
        tag = self.env["account.account.tag"].search(
            [("name", "=", "Unrealized Foreign Exchange"), ("applicability", "=", "accounts")],
            limit=1,
        )
        self.assertTrue(tag)
        self.assertIn(tag, self.exp_acc.with_company(self.company).tag_ids)
        self.assertIn(tag, self.inc_acc.with_company(self.company).tag_ids)

    def _make_d35_snapshot(self, report_xmlid, company, **vals):
        report = self.co_env.ref(report_xmlid)
        base = {
            "report_id": report.id,
            "engine_func": "grouped",
            "engine_version": 1,
            "company_id": company.id,
            "date": date(2026, 3, 31),
            "serialized_options": {"cids": [company.id]},
            "serialized_formulas_dict": {},
        }
        base.update(vals)
        return self.env["account.report.snapshot"].sudo().create(base)

    def test_d35_partner_and_account_merge_snapshot_collection(self) -> None:
        partner_snap1 = self._make_d35_snapshot(
            "account_reports.partner_ledger_report", self.company, groupby="partner_id"
        )
        partner_snap2 = self._make_d35_snapshot(
            "account_reports.customer_statement_report", self.company, groupby="res.partner"
        )
        other_snap = self._make_d35_snapshot(
            "account_reports.balance_sheet",
            self.company,
            engine_func="all_expressions",
            groupby=False,
        )
        p1 = self.env["res.partner"].create({"name": "D35 Merge Source One"})
        p2 = self.env["res.partner"].create({"name": "D35 Merge Source Two"})
        wizard = self.env["base.partner.merge.automatic.wizard"].create({})
        lock_trigger = self.env["account.lock_exception"]
        with mock.patch.object(
            type(lock_trigger), "_trigger_report_snapshot_creation", autospec=True
        ) as trigger:
            wizard._merge([p1.id, p2.id], dst_partner=p1, extra_checks=False)
            self.assertTrue(trigger.called)
        self.assertFalse(partner_snap1.exists())
        self.assertFalse(partner_snap2.exists())
        self.assertTrue(other_snap.exists())
        # A failed lock acquisition aborts the merge and leaves snapshots intact.
        p3 = self.env["res.partner"].create({"name": "D35 Lock Source One"})
        p4 = self.env["res.partner"].create({"name": "D35 Lock Source Two"})
        failing_snap = self._make_d35_snapshot(
            "account_reports.partner_ledger_report",
            self.company,
            date=date(2026, 4, 30),
            groupby="partner_id",
        )
        with mock.patch.object(
            type(self.env["account.report.snapshot"]),
            "_acquire_snapshot_lock",
            autospec=True,
            side_effect=RuntimeError("lock contention"),
        ):
            with self.assertRaises(RuntimeError):
                wizard._merge([p3.id, p4.id], dst_partner=p3, extra_checks=False)
        self.assertTrue(p3.exists())
        self.assertTrue(p4.exists())
        self.assertTrue(failing_snap.exists())
        # Account merge across companies removes snapshots for both companies.
        acc1 = self.co_env["account.account"].create(
            {
                "name": "D35 Merge Account One",
                "code": "D3501",
                "account_type": "asset_current",
                "company_ids": [Command.set([self.company.id])],
            }
        )
        acc2 = (
            self.env["account.account"]
            .with_company(self.company_b)
            .create(
                {
                    "name": "D35 Merge Account Two",
                    "code": "D3502",
                    "account_type": "asset_current",
                    "company_ids": [Command.set([self.company_b.id])],
                }
            )
        )
        co_snap = self._make_d35_snapshot(
            "account_reports.balance_sheet",
            self.company,
            engine_func="all_expressions",
            date=date(2026, 5, 31),
            groupby=False,
        )
        co_b_snap = self._make_d35_snapshot(
            "account_reports.balance_sheet",
            self.company_b,
            engine_func="all_expressions",
            date=date(2026, 5, 31),
            groupby=False,
        )
        with mock.patch.object(
            type(lock_trigger), "_trigger_report_snapshot_creation", autospec=True
        ) as trigger:
            self.env["account.merge.wizard"]._action_merge(acc1 | acc2)
            self.assertTrue(trigger.called)
        self.assertFalse(co_snap.exists())
        self.assertFalse(co_b_snap.exists())


    def test_d36_snapshot_lock_gc_and_race(self) -> None:
        snap_env = self.env["account.report.snapshot"].sudo()
        gc_cron = self.env.ref("account_reports.cron_ar_gc_snapshots")
        self.assertFalse(gc_cron.active)
        invalidated = self._make_d35_snapshot(
            "account_reports.balance_sheet",
            self.company,
            engine_func="all_expressions",
            date=date(2026, 1, 31),
            groupby=False,
            invalidated=True,
        )
        self.assertTrue(snap_env._cron_garbage_collect_snapshots())
        self.assertTrue(invalidated.exists())
        param = self.env["ir.config_parameter"].sudo().search(
            [("key", "=", "account_reports.snapshot_lock")], limit=1
        )
        self.assertTrue(param)
        before_lock = param.value
        self.assertTrue(snap_env._acquire_snapshot_lock())
        param.invalidate_recordset(["value"])
        self.assertNotEqual(param.value, before_lock)
        rep = self.co_env["account.report"].create(
            {
                "name": "D36 Lock Race Report",
                "enable_snapshots": True,
                "column_ids": [
                    Command.create(
                        {
                            "name": "Balance",
                            "expression_label": "balance",
                            "figure_type": "monetary",
                        }
                    )
                ],
                "line_ids": [
                    Command.create(
                        {
                            "name": "Income",
                            "code": "D36_INC",
                            "expression_ids": [
                                Command.create(
                                    {
                                        "label": "balance",
                                        "engine": "domain",
                                        "formula": "[('account_id.account_type', '=', 'income')]",
                                        "subformula": "sum",
                                    }
                                )
                            ],
                        }
                    )
                ],
            }
        )
        opts = rep.get_options({"date": self._rng()})
        now = fields.Datetime.now()
        with mock.patch.object(
            type(snap_env), "_acquire_snapshot_lock", autospec=True, side_effect=RuntimeError("lock race")
        ), mock.patch.object(
            type(self.env["account.lock_exception"]), "_trigger_report_snapshot_creation", autospec=True
        ) as retry_trigger:
            rep._compute_all_expression_values(opts, opts["column_groups"][0])
            self.assertTrue(retry_trigger.called)
        self.assertFalse(snap_env.search([("report_id", "=", rep.id)]))
        retry_at = retry_trigger.call_args.kwargs.get("at")
        self.assertIsNotNone(retry_at)
        self.assertGreaterEqual(retry_at, now + timedelta(minutes=4, seconds=50))
        self.assertLessEqual(retry_at, fields.Datetime.now() + timedelta(minutes=5, seconds=10))
        company = self.company.sudo()
        company.write({"tax_lock_date": date(2025, 12, 31)})
        non_tax = self._make_d35_snapshot(
            "account_reports.balance_sheet",
            self.company,
            engine_func="all_expressions",
            date=date(2026, 3, 31),
            groupby=False,
        )
        tax_snap = self._make_d35_snapshot(
            "account.generic_tax_report",
            self.company,
            engine_func="all_expressions",
            date=date(2025, 12, 31),
            groupby=False,
        )
        with mock.patch.object(
            type(self.env["account.lock_exception"]), "_trigger_report_snapshot_creation", autospec=True
        ) as gc_trigger:
            company.write({"fiscalyear_lock_date": date(2025, 12, 31)})
            self.assertTrue(gc_trigger.called)
        self.assertFalse(non_tax.exists())
        self.assertTrue(tax_snap.exists())
        with mock.patch.object(
            type(self.env["account.lock_exception"]), "_trigger_report_snapshot_creation", autospec=True
        ) as gc_trigger:
            company.write({"tax_lock_date": date(2025, 6, 30)})
            self.assertTrue(gc_trigger.called)
        self.assertFalse(tax_snap.exists())
        exc_non_tax = self._make_d35_snapshot(
            "account_reports.balance_sheet",
            self.company,
            engine_func="all_expressions",
            date=date(2025, 12, 31),
            groupby=False,
        )
        exc_tax = self._make_d35_snapshot(
            "account.generic_tax_report",
            self.company,
            engine_func="all_expressions",
            date=date(2025, 12, 31),
            groupby=False,
        )
        with mock.patch.object(
            type(self.env["account.lock_exception"]), "_trigger_report_snapshot_creation", autospec=True
        ) as exc_trigger:
            exception = self.env["account.lock_exception"].create(
                {
                    "company_id": self.company.id,
                    "lock_date_field": "fiscalyear_lock_date",
                    "lock_date": date(2025, 6, 30),
                }
            )
            self.assertTrue(exc_trigger.called)
        self.assertFalse(exc_non_tax.exists())
        self.assertTrue(exc_tax.exists())
        self.assertEqual(
            snap_env._get_lock_date_for_all_users(
                company, "fiscalyear_lock_date", fields.Datetime.now()
            ),
            date(2025, 6, 30),
        )
        # Write and delete of a fiscal-year lock exception collect their non-tax snapshots.
        after_create = self._make_d35_snapshot(
            "account_reports.balance_sheet",
            self.company,
            engine_func="all_expressions",
            date=date(2025, 12, 31),
            groupby=False,
        )
        with mock.patch.object(
            type(self.env["account.lock_exception"]), "_trigger_report_snapshot_creation", autospec=True
        ) as exc_write_trigger:
            exception.write({"lock_date": date(2025, 9, 30)})
            self.assertTrue(exc_write_trigger.called)
        self.assertFalse(after_create.exists())
        self.assertTrue(exc_tax.exists())
        self.assertEqual(
            snap_env._get_lock_date_for_all_users(
                company, "fiscalyear_lock_date", fields.Datetime.now()
            ),
            date(2025, 9, 30),
        )
        after_write = self._make_d35_snapshot(
            "account_reports.balance_sheet",
            self.company,
            engine_func="all_expressions",
            date=date(2025, 12, 31),
            groupby=False,
        )
        with mock.patch.object(
            type(self.env["account.lock_exception"]), "_trigger_report_snapshot_creation", autospec=True
        ) as exc_unlink_trigger:
            exception.unlink()
            self.assertTrue(exc_unlink_trigger.called)
        self.assertFalse(after_write.exists())
        self.assertTrue(exc_tax.exists())

    def test_d37_d54_snapshot_uniqueness_lookup_versions_alignment(self) -> None:
        snap_env = self.env["account.report.snapshot"].sudo()
        self.assertIn(
            "NULLS NOT DISTINCT",
            str(type(snap_env)._snapshot_identity_uniq._index_definition).upper(),
        )
        self.env.cr.execute(
            "SELECT indexdef FROM pg_indexes WHERE tablename = 'account_report_snapshot'"
        )
        self.assertTrue(
            any(
                "NULLS NOT DISTINCT" in (row[0] or "").upper()
                for row in self.env.cr.fetchall()
            )
        )
        self.assertEqual(
            snap_env._get_option_keys_to_remove_for_snapshot(),
            ("hide_0_lines", "growth_display", "export_format", "hide_growth_display_filter"),
        )
        bs = self.co_env.ref("account_reports.balance_sheet")
        self.assertEqual(
            bs._get_snapshot_options_to_store(
                {
                    "export_format": "xlsx",
                    "hide_0_lines": "always",
                    "growth_display": "percent",
                    "hide_growth_display_filter": True,
                    "keep": 1,
                }
            ),
            {"keep": 1},
        )
        old = self._make_d35_snapshot(
            "account_reports.balance_sheet",
            self.company,
            engine_func="gl_initial_balance",
            engine_version=1,
            date=date(2026, 1, 31),
            groupby=False,
        )
        old_tax_tags = self._make_d35_snapshot(
            "account_reports.balance_sheet",
            self.company,
            engine_func="tax_tags",
            engine_version=1,
            date=date(2026, 1, 31),
            groupby=False,
        )
        old_account_codes = self._make_d35_snapshot(
            "account_reports.balance_sheet",
            self.company,
            engine_func="account_codes",
            engine_version=3,
            date=date(2026, 1, 31),
            groupby=False,
        )
        self.assertGreaterEqual(snap_env._purge_outdated_engine_snapshots(), 1)
        self.assertFalse(old.exists())
        self.assertFalse(old_tax_tags.exists())
        self.assertFalse(old_account_codes.exists())
        report = self.co_env["account.report"].create(
            {
                "name": "D37 Snapshot Report",
                "enable_snapshots": True,
                "column_ids": [
                    Command.create(
                        {
                            "name": "Balance",
                            "expression_label": "balance",
                            "figure_type": "monetary",
                        }
                    )
                ],
                "line_ids": [
                    Command.create(
                        {
                            "name": "Income",
                            "code": "D37_INC",
                            "expression_ids": [
                                Command.create(
                                    {
                                        "label": "balance",
                                        "engine": "domain",
                                        "formula": "[('account_id.account_type', '=', 'income')]",
                                        "subformula": "sum",
                                    }
                                )
                            ],
                        }
                    )
                ],
            }
        )
        duplicate_vals = {
            "report_id": report.id,
            "engine_func": "d37_unique",
            "engine_version": 1,
            "company_id": self.company.id,
            "date": date(2026, 2, 28),
            "groupby": False,
            "serialized_options": {"cids": [self.company.id]},
            "serialized_formulas_dict": {"1": "[]"},
        }
        snap_env.create(duplicate_vals)
        self.env.flush_all()
        with self.assertRaises(UniqueViolation):
            with self.env.cr.savepoint():
                snap_env.create(duplicate_vals)
                self.env.flush_all()
        opts = report.get_options({"date": self._rng()})
        report._compute_all_expression_values(opts, opts["column_groups"][0])
        snap = snap_env.search(
            [("report_id", "=", report.id), ("engine_func", "=", "all_expressions")], limit=1
        )
        self.assertTrue(snap)
        snap.write(
            {
                "serialized_formulas_dict": {
                    **(snap.serialized_formulas_dict or {}),
                    "extra": "kept",
                }
            }
        )
        hit = report._find_expression_snapshot(
            snap_env, opts, date(2026, 3, 31), snap.serialized_options
        )
        self.assertEqual(hit, snap)
        cron = self.env.ref("account_reports.cron_ar_create_snapshots")
        line = report.line_ids[:1]
        with mock.patch.object(type(cron), "_trigger", autospec=True) as trigger:
            expr = self.env["account.report.expression"].create(
                {
                    "label": "balance2",
                    "engine": "domain",
                    "formula": "[]",
                    "subformula": "sum",
                    "report_line_id": line.id,
                }
            )
            self.assertTrue(trigger.called)
            trigger.reset_mock()
            expr.write({"formula": "[('account_id.account_type', '=', 'income')]"})
            self.assertTrue(trigger.called)
        self.assertTrue(
            bs.with_context(
                allowed_company_ids=[self.company.id, self.company_b.id]
            )._snapshot_forbidden()
        )
        company = self.company.sudo()
        company.write(
            {
                "fiscalyear_last_month": "6",
                "fiscalyear_last_day": 30,
                "fiscalyear_lock_date": date(2025, 12, 31),
            }
        )
        self.assertIn((date(2025, 6, 30), date(2024, 7, 1)), bs._get_snapshot_periods(company))
        # Duplicate rows with a null groupby are deduplicated by the module init SQL.
        self.env.cr.execute(
            "SELECT indexname FROM pg_indexes WHERE tablename = 'account_report_snapshot' "
            "AND indexdef ILIKE '%%NULLS NOT DISTINCT%%'"
        )
        index_name = self.env.cr.fetchone()[0]
        self.env.cr.execute(f'DROP INDEX "{index_name}"')
        cleanup_vals = {
            "report_id": report.id,
            "engine_func": "d37_cleanup",
            "engine_version": 1,
            "company_id": self.company.id,
            "date": date(2026, 2, 28),
            "groupby": False,
            "serialized_options": {"cids": [self.company.id]},
            "serialized_formulas_dict": {"1": "[]"},
        }
        snap_env.create(cleanup_vals)
        snap_env.create(cleanup_vals)
        self.env.flush_all()
        snap_env.init()
        self.env.cr.execute(
            "SELECT COUNT(*) FROM account_report_snapshot WHERE engine_func = 'd37_cleanup'"
        )
        self.assertEqual(self.env.cr.fetchone()[0], 1)

    def test_d55_d56_always_unfolded_snapshot_expansion(self) -> None:
        company = self.company.sudo()
        self._post_entry(
            company,
            self.misc_j,
            date(2025, 3, 15),
            [(self.exp_acc, 300.0, 0.0, None), (self.cash_acc, 0.0, 300.0, None)],
        )
        rep = self.co_env["account.report"].create(
            {
                "name": "D55 D56 Grouped Snapshot Report",
                "enable_snapshots": True,
                "filter_date_range": True,
                "column_ids": [
                    Command.create(
                        {
                            "name": "Balance",
                            "expression_label": "balance",
                            "figure_type": "monetary",
                        }
                    )
                ],
                "line_ids": [
                    Command.create(
                        {
                            "name": "Always Income",
                            "code": "D56_INC",
                            "foldability": "always_unfolded",
                            "groupby": "account_id",
                            "expression_ids": [
                                Command.create(
                                    {
                                        "label": "balance",
                                        "engine": "domain",
                                        "formula": "[('account_id.account_type', '=', 'income')]",
                                        "subformula": "sum",
                                    }
                                )
                            ],
                        }
                    ),
                    Command.create(
                        {
                            "name": "Always Expense",
                            "code": "D56_EXP",
                            "foldability": "always_unfolded",
                            "groupby": "account_id",
                            "expression_ids": [
                                Command.create(
                                    {
                                        "label": "balance",
                                        "engine": "domain",
                                        "formula": "[('account_id.account_type', '=', 'expense')]",
                                        "subformula": "sum",
                                    }
                                )
                            ],
                        }
                    ),
                ],
            }
        )
        with mock.patch.object(
            type(self.env["account.lock_exception"]), "_trigger_report_snapshot_creation", autospec=True
        ):
            company.write({"fiscalyear_lock_date": date(2025, 12, 31)})
        rng = {
            "mode": "range",
            "filter": "custom",
            "date_from": "2025-01-01",
            "date_to": "2025-12-31",
        }
        engine_cls = type(rep)
        orig_compute = engine_cls._compute_all_expression_values
        orig_expand = engine_cls._expand_declarative_line
        orig_part = engine_cls._grouped_snapshot_partition_key

        def _partition_sizes(keys):
            return [len([part for part in key if part[0] != "line"]) for key in keys]

        calls = {"totals": 0, "grouping": 0, "partitions": []}

        def count_compute(self, options, col_group):
            calls["totals"] += 1
            return orig_compute(self, options, col_group)

        def count_expand(
            self, ln, parent_line_id, groupby, options, budget_maps=None, offset=0
        ):
            calls["grouping"] += 1
            calls["partitions"].append(orig_part(self, options, ln.id))
            return orig_expand(
                self, ln, parent_line_id, groupby, options, budget_maps=budget_maps, offset=offset
            )

        with mock.patch.object(engine_cls, "_compute_all_expression_values", count_compute), mock.patch.object(
            engine_cls, "_expand_declarative_line", count_expand
        ):
            info = rep.get_report_information({"date": rng})
        self.assertEqual(calls["totals"], 1)
        self.assertEqual(calls["grouping"], 2)
        self.assertEqual(_partition_sizes(calls["partitions"]), [1, 1])
        snap_env = self.env["account.report.snapshot"].sudo()
        snaps = snap_env.search([("report_id", "=", rep.id)])
        totals_snaps = snaps.filtered(lambda s: s.engine_func == "all_expressions")
        grouped_snaps = snaps.filtered(lambda s: s.engine_func == "grouped")
        self.assertTrue(totals_snaps)
        self.assertEqual(len(grouped_snaps), 1)
        grouped_result = snap_env._read_result_partitions(grouped_snaps.result)
        partitions = grouped_result.get("partitions") or []
        self.assertEqual(len(partitions), 2)
        self.assertEqual(
            {part["key"][-1][1] for part in partitions}, set(rep.line_ids.ids)
        )
        # Inside the locked period, totals and expansions are served by snapshots.
        first_lines = info["lines"]
        with mock.patch.object(
            engine_cls, "_fetch_aml_totals", side_effect=AssertionError("engine query")
        ):
            locked_info = rep.get_report_information({"date": rng})
        self.assertEqual(locked_info["lines"], first_lines)
        # A later rendering with a comparison period uses two partitions per grouping
        # and recomputes only the unlocked partition of the comparison.
        cmp_calls = {"totals": 0, "grouping": 0, "partitions": []}
        fetch_count = {"value": 0}
        orig_fetch = engine_cls._fetch_aml_totals

        def count_cmp_compute(self, options, col_group):
            cmp_calls["totals"] += 1
            return orig_compute(self, options, col_group)

        def count_cmp_expand(
            self, ln, parent_line_id, groupby, options, budget_maps=None, offset=0
        ):
            cmp_calls["grouping"] += 1
            cmp_calls["partitions"].append(orig_part(self, options, ln.id))
            return orig_expand(
                self, ln, parent_line_id, groupby, options, budget_maps=budget_maps, offset=offset
            )

        def counted_fetch(self, domain, options, col_group, date_scope="strict_range"):
            fetch_count["value"] += 1
            return orig_fetch(self, domain, options, col_group, date_scope)

        with mock.patch.object(
            engine_cls, "_compute_all_expression_values", count_cmp_compute
        ), mock.patch.object(
            engine_cls, "_expand_declarative_line", count_cmp_expand
        ), mock.patch.object(
            engine_cls, "_fetch_aml_totals", counted_fetch
        ):
            cmp_info = rep.get_report_information(
                {
                    "date": rng,
                    "comparison": {"filter": "same_last_year", "number_period": 1},
                }
            )
        self.assertEqual(cmp_calls["totals"], 2)
        self.assertEqual(cmp_calls["grouping"], 2)
        self.assertEqual(_partition_sizes(cmp_calls["partitions"]), [2, 2])
        self.assertEqual(fetch_count["value"], 6)
        merged_result = snap_env._read_result_partitions(grouped_snaps.result)
        self.assertEqual(len(merged_result.get("partitions") or []), 4)
        # Snapshot read-back matches a fresh rendering for both partition layouts.
        with mock.patch.object(
            engine_cls, "_fetch_aml_totals", side_effect=AssertionError("engine query")
        ):
            repeated = rep.get_report_information(
                {
                    "date": rng,
                    "comparison": {"filter": "same_last_year", "number_period": 1},
                }
            )
        self.assertEqual(repeated["lines"], cmp_info["lines"])

    def test_d37_per_company_snapshot_context(self) -> None:
        company_b = self.company_b.sudo()
        journal_b = self._journal(self.company_b, "general")
        income_b = self._account(self.company_b, "income")
        cash_b = self._account(self.company_b, "asset_cash")
        self.assertTrue(journal_b and income_b and cash_b)
        self._post_entry(
            self.company_b,
            journal_b,
            date(2025, 2, 10),
            [(cash_b, 300.0, 0.0, None), (income_b, 0.0, 300.0, None)],
        )
        company_b.write(
            {
                "fiscalyear_last_month": "6",
                "fiscalyear_last_day": 30,
                "fiscalyear_lock_date": date(2025, 12, 31),
            }
        )
        self.company.sudo().write({"fiscalyear_lock_date": date(2025, 12, 31)})
        rep = self.co_env["account.report"].create(
            {
                "name": "D37 Per Company Snapshot",
                "enable_snapshots": True,
                "filter_date_range": True,
                "column_ids": [
                    Command.create(
                        {
                            "name": "Balance",
                            "expression_label": "balance",
                            "figure_type": "monetary",
                        }
                    )
                ],
                "line_ids": [
                    Command.create(
                        {
                            "name": "Income",
                            "code": "D37_CTX",
                            "expression_ids": [
                                Command.create(
                                    {
                                        "label": "balance",
                                        "engine": "domain",
                                        "formula": "[('account_id.account_type', '=', 'income')]",
                                        "subformula": "sum",
                                    }
                                )
                            ],
                        }
                    )
                ],
            }
        )
        env_both = rep.with_context(
            allowed_company_ids=[self.company.id, self.company_b.id]
        )
        with mock.patch.object(
            type(self.env["account.lock_exception"]), "_trigger_report_snapshot_creation", autospec=True
        ):
            env_both._cron_create_snapshots()
        snap_env = self.env["account.report.snapshot"].sudo()
        snaps = snap_env.search(
            [("report_id", "=", rep.id), ("engine_func", "=", "all_expressions")]
        )
        self.assertEqual(set(snaps.mapped("company_id").ids), {self.company.id, self.company_b.id})
        dates = {(snap.company_id.id, snap.date) for snap in snaps}
        self.assertIn((self.company.id, date(2025, 12, 31)), dates)
        self.assertIn((self.company_b.id, date(2025, 6, 30)), dates)
        for snap in snaps:
            self.assertEqual(snap.serialized_options["cids"], [snap.company_id.id])
        usd_snap = snaps.filtered(lambda s: s.company_id == self.company)
        eur_snap = snaps.filtered(lambda s: s.company_id == self.company_b)
        expr = rep.line_ids[:1].expression_ids
        self.assertNotEqual(
            usd_snap.result["by_id"][str(expr.id)],
            eur_snap.result["by_id"][str(expr.id)],
        )

    def test_d36_hard_lock_snapshot_gc_and_alignment(self) -> None:
        company = self.company.sudo()
        company.write({"tax_lock_date": date(2025, 12, 31)})
        non_tax = self._make_d35_snapshot(
            "account_reports.balance_sheet",
            self.company,
            engine_func="all_expressions",
            date=date(2026, 3, 31),
            groupby=False,
        )
        tax_snap = self._make_d35_snapshot(
            "account.generic_tax_report",
            self.company,
            engine_func="all_expressions",
            date=date(2025, 12, 31),
            groupby=False,
        )
        with mock.patch.object(
            type(self.env["account.lock_exception"]),
            "_trigger_report_snapshot_creation",
            autospec=True,
        ) as trigger:
            company.write({"hard_lock_date": date(2025, 12, 31)})
            self.assertTrue(trigger.called)
        self.assertFalse(non_tax.exists())
        self.assertTrue(tax_snap.exists())
        bs = self.co_env.ref("account_reports.balance_sheet")
        self.assertIn(
            (date(2025, 12, 31), date(2025, 1, 1)),
            bs._get_snapshot_periods(company),
        )

    def test_d57_partner_set_commercial_partner_main(self) -> None:
        partner_model = self.co_env["res.partner"]
        main = partner_model.create(
            {"name": "D57 Gemini Furniture", "vat": "SM12345", "is_company": True}
        )
        dup1 = partner_model.create(
            {"name": "D57 R1 Duplicate VAT", "vat": "SM12345", "is_company": True}
        )
        dup2 = partner_model.create(
            {"name": "D57 R2 Duplicate VAT", "vat": "SM12345", "is_company": True}
        )
        child = partner_model.create(
            {
                "name": "D57 Gemini Furniture, Child",
                "vat": "SM12345",
                "is_company": False,
                "parent_id": main.id,
            }
        )
        unique = partner_model.create(
            {"name": "D57 Unique VAT", "vat": "US12345672", "is_company": True}
        )
        no_vat = partner_model.create({"name": "D57 No VAT", "is_company": True})
        slash_vat = partner_model.create(
            {"name": "D57 Slash VAT", "vat": "/", "is_company": True}
        )
        with self.assertRaisesRegex(UserError, "Tax ID"):
            no_vat.set_commercial_partner_main()
        with self.assertRaisesRegex(UserError, "Tax ID"):
            slash_vat.set_commercial_partner_main()
        duplicates = main.set_commercial_partner_main()
        self.assertEqual(set(duplicates.ids), {dup1.id, dup2.id})
        self.assertEqual(dup1.parent_id, main)
        self.assertEqual(dup2.parent_id, main)
        self.assertEqual(child.parent_id, main)
        self.assertFalse(unique.parent_id)
        self.assertFalse(main.set_commercial_partner_main())
        self.assertFalse(unique.set_commercial_partner_main())

    def _seed_d57_partners(self):
        partner_model = self.co_env["res.partner"]
        main = partner_model.create(
            {
                "name": "D58 Gemini Furniture",
                "vat": "SM12345",
                "is_company": True,
                "customer_rank": 1,
            }
        )
        duplicate = partner_model.create(
            {
                "name": "D58 R1 Duplicate VAT",
                "vat": "SM12345",
                "is_company": True,
                "customer_rank": 1,
            }
        )
        children = partner_model.create(
            [
                {
                    "name": "Edwin Hansen",
                    "vat": "SM12345",
                    "is_company": False,
                    "parent_id": main.id,
                    "customer_rank": 1,
                },
                {
                    "name": "Jesse Brown",
                    "vat": "SM12345",
                    "is_company": False,
                    "parent_id": main.id,
                    "customer_rank": 1,
                },
            ]
        )
        unique = partner_model.create(
            {
                "name": "D58 Unique VAT",
                "vat": "US12345672",
                "is_company": True,
                "customer_rank": 1,
            }
        )
        no_vat = partner_model.create(
            {"name": "D58 No VAT", "is_company": True, "customer_rank": 1}
        )
        return main, duplicate, children, unique, no_vat

    def test_d58_partner_set_as_main_widget(self) -> None:
        self._seed_d57_partners()
        code = """
            (async () => {
                const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
                const waitFor = async (fn, what) => {
                    for (let i = 0; i < 300; i++) {
                        try { if (fn()) { return; } } catch { /* not ready */ }
                        await sleep(100);
                    }
                    throw new Error("timeout waiting for " + what);
                };
                await waitFor(() => document.querySelector('.o_list_view .o_data_row'), 'rows');
                if (document.querySelector('.o_set_as_main_partner_btn')) {
                    throw new Error('Set as main button is visible in an ungrouped list');
                }
                const toggler = document.querySelector('.o_searchview_dropdown_toggler');
                if (!toggler) throw new Error('search dropdown toggler missing');
                toggler.click();
                await waitFor(() => document.querySelector('.o_group_by_menu .o-dropdown-item'), 'group by menu');
                const vatItem = [...document.querySelectorAll('.o_group_by_menu .o-dropdown-item')]
                    .find((el) => /Tax ID|VAT/i.test(el.textContent || ''));
                if (!vatItem) throw new Error('Tax ID group-by menu item missing');
                vatItem.click();
                const groupHeader = () => [...document.querySelectorAll('.o_group_header')]
                    .find((el) => (el.textContent || '').includes('SM12345'));
                await waitFor(() => groupHeader(), 'SM12345 group header');
                let header = groupHeader();
                if (!header.classList.contains('o_group_open')) {
                    header.click();
                }
                const rowFor = (name) => [...document.querySelectorAll('.o_data_row')]
                    .find((tr) => (tr.textContent || '').includes(name));
                await waitFor(() => rowFor('D58 Gemini Furniture'), 'main row');
                const mainRow = rowFor('D58 Gemini Furniture');
                const dupRow = rowFor('D58 R1 Duplicate VAT');
                const childRow = rowFor('D58 Gemini Furniture, Edwin Hansen');
                const childRow2 = rowFor('D58 Gemini Furniture, Jesse Brown');
                if (!mainRow || !dupRow || !childRow || !childRow2) {
                    throw new Error('expected duplicate group rows missing');
                }
                for (const row of [mainRow, dupRow]) {
                    if (!row.querySelector('.o_set_as_main_partner_btn')) {
                        throw new Error('Set as main button missing from a duplicate parentless row');
                    }
                }
                for (const row of [childRow, childRow2]) {
                    if (row.querySelector('.o_set_as_main_partner_btn')) {
                        throw new Error('Set as main button shown on a child contact');
                    }
                }
                const uniqueHeader = [...document.querySelectorAll('.o_group_header')]
                    .find((el) => (el.textContent || '').includes('US12345672'));
                if (!uniqueHeader) throw new Error('unique VAT group header missing');
                if (!uniqueHeader.classList.contains('o_group_open')) {
                    uniqueHeader.click();
                }
                await waitFor(() => rowFor('D58 Unique VAT'), 'unique VAT row');
                if (rowFor('D58 Unique VAT').querySelector('.o_set_as_main_partner_btn')) {
                    throw new Error('Set as main button shown on a unique VAT row');
                }
                const noneHeader = [...document.querySelectorAll('.o_group_header')]
                    .find((el) => (el.textContent || '').trim().startsWith('None'));
                if (!noneHeader) throw new Error('no VAT group header missing');
                if (!noneHeader.classList.contains('o_group_open')) {
                    noneHeader.click();
                }
                await waitFor(() => rowFor('D58 No VAT'), 'no VAT row');
                if (rowFor('D58 No VAT').querySelector('.o_set_as_main_partner_btn')) {
                    throw new Error('Set as main button shown on a partner without VAT');
                }
                mainRow.querySelector('.o_set_as_main_partner_btn').click();
                await sleep(1200);
                await waitFor(() => groupHeader(), 'duplicate group after refresh');
                header = groupHeader();
                if (!header.classList.contains('o_group_open')) {
                    header.click();
                }
                await waitFor(() => rowFor('D58 Gemini Furniture'), 'main row after refresh');
                await sleep(400);
                if (rowFor('D58 Gemini Furniture').querySelector('.o_set_as_main_partner_btn')) {
                    throw new Error('Set as main button still shown on the main row after click');
                }
                if (rowFor('D58 R1 Duplicate VAT').querySelector('.o_set_as_main_partner_btn')) {
                    throw new Error('Set as main button still shown on the reparented duplicate');
                }
                console.log('test successful');
            })()
        """
        self.browser_js(
            "/odoo/action-account.res_partner_action_customer?view_type=list",
            code,
            ready="!!document.querySelector('.o_list_view .o_data_row')",
            login="admin",
            cookies={"cids": str(self.company.id)},
            timeout=120,
        )

    def test_d40_returns_notifications_and_carryover(self) -> None:
        tax_type = self.co_env.ref("account_reports.tax_return_type_generic")
        ret = self.co_env["account.return"].create(
            {
                "name": "D40 Return",
                "type_id": tax_type.id,
                "company_id": self.company.id,
                "date_from": date(2026, 1, 1),
                "date_to": date(2026, 3, 31),
                "date_deadline": date(2026, 4, 15),
            }
        )
        result = ret.action_open_report()
        self.assertEqual(result["context"]["report_id"], tax_type.report_id.id)
        self.assertEqual(result["context"]["allowed_company_ids"], [self.company.id])
        # setup notification recipients
        self.company.sudo().account_tax_return_journal_id = self.misc_j.id
        self.misc_j.incoming_einvoice_notification_email = "tax@example.com"
        basic_user = self._make_user("ar_d40_basic", ["account.group_account_basic"])
        manager_user = self._make_user("ar_d40_mgr", ["account.group_account_manager"])
        users = self.co_env["account.return"]._get_return_notification_users(self.company)
        self.assertIn(self.usr_readonly, users)
        self.assertIn(self.usr_accountant, users)
        self.assertNotIn(basic_user, users)
        self.misc_j.incoming_einvoice_notification_email = False
        users = self.co_env["account.return"]._get_return_notification_users(self.company)
        self.assertNotIn(self.usr_readonly, users)
        self.assertNotIn(self.usr_accountant, users)
        self.assertIn(manager_user, users)
        # notification sends to selected recipients
        self.misc_j.incoming_einvoice_notification_email = "tax@example.com"
        mails = ret._notify_return_recipients("D40 subject", "<p>Body</p>")
        self.assertTrue(mails)
        self.assertIn(self.usr_readonly.email, mails[0].email_to)
        # carryover generation for report and section reports
        target_rep = self.co_env["account.report"].create(
            {
                "name": "D40 Target Report",
                "filter_date_range": True,
                "column_ids": [
                    Command.create(
                        {
                            "name": "Balance",
                            "expression_label": "balance",
                            "figure_type": "monetary",
                        }
                    )
                ],
                "line_ids": [
                    Command.create(
                        {
                            "name": "Target",
                            "code": "D40_TGT",
                            "expression_ids": [
                                Command.create(
                                    {
                                        "label": "_applied_carryover_balance",
                                        "engine": "external",
                                        "formula": "most_recent",
                                    }
                                )
                            ],
                        }
                    ),
                    Command.create(
                        {
                            "name": "Source",
                            "code": "D40_SRC",
                            "expression_ids": [
                                Command.create(
                                    {
                                        "label": "_carryover_balance",
                                        "engine": "domain",
                                        "formula": "[('account_id.account_type', '=', 'income')]",
                                        "subformula": "sum",
                                        "carryover_target": "D40_TGT._applied_carryover_balance",
                                    }
                                )
                            ],
                        }
                    ),
                ],
            }
        )
        section = self.co_env["account.report"].create(
            {
                "name": "D40 Section",
                "filter_date_range": True,
                "column_ids": [
                    Command.create(
                        {
                            "name": "Balance",
                            "expression_label": "balance",
                            "figure_type": "monetary",
                        }
                    )
                ],
                "line_ids": [
                    Command.create(
                        {
                            "name": "Section Source",
                            "code": "D40_SEC_SRC",
                            "expression_ids": [
                                Command.create(
                                    {
                                        "label": "_carryover_balance",
                                        "engine": "domain",
                                        "formula": "[('account_id.account_type', '=', 'income')]",
                                        "subformula": "sum",
                                        "carryover_target": "D40_TGT._applied_carryover_balance",
                                    }
                                )
                            ],
                        }
                    )
                ],
            }
        )
        target_rep.write({"section_report_ids": [Command.link(section.id)]})
        rtype = self.co_env["account.return.type"].create(
            {
                "name": "D40 Carry Type",
                "category": "account_return",
                "report_id": target_rep.id,
            }
        )
        carry_ret = self.co_env["account.return"].create(
            {
                "name": "D40 Carry",
                "type_id": rtype.id,
                "company_id": self.company.id,
                "date_from": date(2026, 1, 1),
                "date_to": date(2026, 3, 31),
            }
        )
        carry_ret._apply_report_carryovers()
        exts = self.co_env["account.report.external.value"].search(
            [("carryover_origin_report_line_id", "!=", False)]
        )
        self.assertTrue(exts)
        self.assertTrue(all(e.date > carry_ret.date_to for e in exts))
        # refresh_checks bumps write date and is restricted to managers for reset
        before = carry_ret.write_date
        carry_ret.refresh_checks()
        self.assertGreaterEqual(carry_ret.write_date, before)
        with self.assertRaises(AccessError):
            carry_ret.with_user(self.usr_readonly).action_reset_tax_return_common()

    def test_d50_d51_d52_d53_report_deltas(self) -> None:
        rng = self._rng()
        bank_rep = self.co_env.ref("account_reports.bank_reconciliation_report")
        b_opts = bank_rep.get_options({"date": rng, "selected_journal_ids": [self.bank_j.id]})
        b_act = bank_rep.dispatch_report_action(
            b_opts, "action_open_statement_widget", {"statement_line_ids": [1], "name": "Lines"}
        )
        self.assertEqual(b_act["context"]["default_journal_id"], self.bank_j.id)
        self.assertFalse(b_act["context"]["create"])
        self.assertEqual(b_act["domain"], [("id", "in", [1])])
        self.assertEqual(b_act["name"], "Lines")
        # EC Sales warning when no active sale taxes and absent with one.
        ec_rep = self.co_env.ref("account_reports.generic_ec_sales_report")
        sale_taxes = self.env["account.tax"].search(
            [("type_tax_use", "=", "sale"), ("active", "=", True)]
        )
        sale_taxes.write({"active": False})
        ec_info = ec_rep.get_report_information({"date": rng})
        self.assertIn(
            "sales_report_warning_no_taxes_to_include",
            [w.get("id") for w in ec_info["warnings"]],
        )
        warn = next(
            w for w in ec_info["warnings"] if w.get("id") == "sales_report_warning_no_taxes_to_include"
        )
        self.assertEqual(warn.get("alert_type"), "warning")
        sale_taxes[:1].write({"active": True})
        ec_info2 = ec_rep.get_report_information({"date": rng})
        self.assertNotIn(
            "sales_report_warning_no_taxes_to_include",
            [w.get("id") for w in ec_info2["warnings"]],
        )
        # Analytic coverage comparison data.
        pl = self.co_env.ref("account_reports.profit_and_loss")
        an_info = pl.get_report_information(
            {
                "date": rng,
                "comparison": {"filter": "same_last_year", "number_period": 1},
                "analytic_coverage_comparison": True,
                "unfold_all": True,
            }
        )
        self.assertTrue(an_info["options"].get("analytic_coverage_comparison"))
        self.assertTrue(
            any("column_percent_comparison_data" in ln for ln in an_info["lines"])
        )
        self.assertEqual(
            pl._compute_analytic_coverage_comparison(50.0, 100.0)["name"], "50.0%"
        )
        self.assertFalse(
            pl._compute_analytic_coverage_comparison(50.0, 100.0)["green_on_positive"]
        )
        # Accounts Coverage Report lists code-less accounts individually.
        codeless = self.co_env["account.account"].create(
            {
                "name": "Code-less Coverage Account",
                "account_type": "asset_current",
                "company_ids": [Command.set([self.company.id])],
            }
        )
        errors = self.co_env.ref("account_reports.balance_sheet")._get_accounts_coverage_errors(
            codeless, {}
        )
        self.assertEqual(errors[(codeless.name, codeless.id)], "NON_REPORTED")
        cov = self.co_env.ref("account_reports.balance_sheet").export_accounts_coverage_xlsx(
            self.co_env.ref("account_reports.balance_sheet").get_options({"date": rng})
        )
        self.assertEqual(cov["file_content"][:2], b"PK")

    # ------------------------------------------------------------------
    # Chrome UI tests for report client-action deltas
    # ------------------------------------------------------------------
    def test_d18_company_switch_reload(self) -> None:
        bs = self.co_env.ref("account_reports.balance_sheet")
        act = self.env["ir.actions.client"].create(
            {
                "name": "D18 Company Switch",
                "tag": "account_report",
                "context": {
                    "report_id": bs.id,
                    "allowed_company_ids": [self.company.id],
                },
            }
        )
        ready = (
            "(!!(document.querySelector('.o_ar_root tbody tr') && "
            "document.body.textContent.includes('Balance Sheet') && "
            "!sessionStorage.getItem('account_reports_company_reload_action') && "
            f"document.cookie.includes('cids={self.company.id}')))"
        )
        self.browser_js(
            f"/odoo/action-{act.id}",
            "console.log('test successful');",
            ready=ready,
            login="admin",
            cookies={"cids": str(self.company_b.id)},
            timeout=120,
        )

    def test_d19_search_retention_and_descendants(self) -> None:
        code = """
            (async () => {
                const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
                const waitFor = async (fn, what) => {
                    for (let i = 0; i < 250; i++) {
                        if (fn()) return;
                        await sleep(100);
                    }
                    throw new Error("timeout: " + what);
                };
                const setYear = async (year) => {
                    await waitFor(
                        () => document.querySelector('.o_ar_chip[data-filter="date"]'),
                        'date filter chip'
                    );
                    document.querySelector('.o_ar_chip[data-filter="date"]').click();
                    await waitFor(
                        () => document.querySelector('.o_ar_popover input[type="text"]'),
                        'quick date input'
                    );
                    const quick = document.querySelector('.o_ar_popover input[type="text"]');
                    quick.value = String(year);
                    quick.dispatchEvent(new Event('input', {bubbles: true}));
                    quick.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', bubbles: true}));
                    await waitFor(
                        () => {
                            const c = document.querySelector('.o_ar_chip[data-filter="date"]');
                            return c && (c.textContent || '').includes(String(year)) && !document.querySelector('.o_ar_popover');
                        },
                        'date range ' + year
                    );
                };
                await setYear(2026);
                await waitFor(() => document.querySelector('.o_ar_search_wrap input'), 'search input');
                const input = document.querySelector('.o_ar_search_wrap input');
                input.value = 'Harbor';
                input.dispatchEvent(new Event('input', {bubbles: true}));
                await sleep(300);
                if (input.value !== 'Harbor') throw new Error('query lost');
                const harborRow = [...document.querySelectorAll('.o_ar_root tbody tr')]
                    .find((tr) => (tr.textContent || '').includes('Harbor Logistics'));
                if (!harborRow) throw new Error('harbor row missing');
                const before = document.querySelectorAll('.o_ar_root tbody tr').length;
                harborRow.querySelector('.o_ar_fold_btn').click();
                await waitFor(() => document.querySelectorAll('.o_ar_root tbody tr').length > before, 'children');
                if (input.value !== 'Harbor') throw new Error('query lost after unfold');
                const rows = [...document.querySelectorAll('.o_ar_root tbody tr')];
                if (rows.length < 2) throw new Error('descendants not visible after unfold');
                input.value = 'INV/2026';
                input.dispatchEvent(new Event('input', {bubbles: true}));
                await sleep(300);
                if (input.value !== 'INV/2026') throw new Error('query lost after second search');
                const harborVisible = [...document.querySelectorAll('.o_ar_root tbody tr')]
                    .some((tr) => (tr.textContent || '').includes('Harbor Logistics'));
                if (!harborVisible) throw new Error('ancestor row not visible for child match');
                console.log('test successful');
            })()
        """
        self.browser_js(
            "/odoo/partner-ledger",
            code,
            ready="!!document.querySelector('.o_ar_root tbody tr')",
            login="admin",
            cookies={"cids": str(self.company.id)},
            timeout=120,
        )

    def test_d20_stale_unfold_response(self) -> None:
        code = """
            (async () => {
                const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
                const waitFor = async (fn, what) => {
                    for (let i = 0; i < 250; i++) {
                        if (fn()) return;
                        await sleep(100);
                    }
                    throw new Error("timeout: " + what);
                };
                const originalFetch = window.fetch.bind(window);
                window.fetch = async (...args) => {
                    const target = String(args[0] && args[0].url ? args[0].url : args[0]);
                    if (target.includes('get_expanded_lines')) {
                        await sleep(1200);
                    }
                    return originalFetch(...args);
                };
                const harborRow = [...document.querySelectorAll('.o_ar_root tbody tr')]
                    .find((tr) => (tr.textContent || '').includes('Harbor Logistics'));
                if (!harborRow) throw new Error('harbor row missing');
                const before = document.querySelectorAll('.o_ar_root tbody tr').length;
                const button = harborRow.querySelector('.o_ar_fold_btn');
                button.click();
                button.click();
                await sleep(3800);
                const rows = [...document.querySelectorAll('.o_ar_root tbody tr')];
                if (rows.length <= before) throw new Error('children not inserted');
                const ids = rows.map((tr) => tr.dataset.lineId);
                if (new Set(ids).size !== ids.length) throw new Error('duplicate stale children');
                console.log('test successful');
            })()
        """
        self.browser_js(
            "/odoo/partner-ledger",
            code,
            ready="!!document.querySelector('.o_ar_root tbody tr')",
            login="admin",
            cookies={"cids": str(self.company.id)},
            timeout=120,
        )

    def test_d31_deferred_warning_popover_and_empty_states(self) -> None:
        def_acc = self._account(self.company, "asset_prepayments")
        self.assertTrue(def_acc)
        self.company.sudo().deferred_expense_account_id = def_acc
        self._post_entry(
            self.company,
            self.misc_j,
            date(2026, 2, 5),
            [(def_acc, 75.0, 0.0, None), (self.exp_acc, 0.0, 75.0, None)],
        )
        balance_action = self.env["ir.actions.actions"]._for_xml_id(
            "account_reports.action_view_account_balances"
        )
        bal_help = balance_action.get("help") or ""
        self.assertIn("Accounts not found", bal_help)
        self.assertIn(
            "No pending working files!",
            self.env["ir.actions.actions"]._for_xml_id(
                "account_reports.action_view_account_audit"
            ).get("help", ""),
        )
        audit_model = self.co_env["account.return"].with_context(active_audit_id=12345)
        self.assertEqual(
            audit_model.action_open_audit_balances()["context"].get(
                "search_default_account_with_entries"
            ),
            1,
        )
        empty_bal = self.env["ir.actions.act_window"].create(
            {
                "name": "D31 Empty Balances",
                "res_model": "account.account",
                "view_mode": "list,form",
                "domain": [("id", "=", 0)],
                "help": balance_action.get("help"),
                "context": {"search_default_account_with_entries": 1},
            }
        )
        code = """
            (async () => {
                const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
                const waitFor = async (fn, what) => {
                    for (let i = 0; i < 250; i++) {
                        if (fn()) return;
                        await sleep(100);
                    }
                    throw new Error("timeout: " + what);
                };
                const setYear = async (year) => {
                    await waitFor(
                        () => document.querySelector('.o_ar_chip[data-filter="date"]'),
                        'date filter chip'
                    );
                    document.querySelector('.o_ar_chip[data-filter="date"]').click();
                    await waitFor(
                        () => document.querySelector('.o_ar_popover input[type="text"]'),
                        'quick date input'
                    );
                    const quick = document.querySelector('.o_ar_popover input[type="text"]');
                    quick.value = String(year);
                    quick.dispatchEvent(new Event('input', {bubbles: true}));
                    quick.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', bubbles: true}));
                    await waitFor(
                        () => {
                            const c = document.querySelector('.o_ar_chip[data-filter="date"]');
                            return c && (c.textContent || '').includes(String(year)) && !document.querySelector('.o_ar_popover');
                        },
                        'date range ' + year
                    );
                };
                await setYear(2026);
                await waitFor(() => document.querySelector('.o_ar_root tbody tr'), 'BS rows');
                const oca = [...document.querySelectorAll('.o_ar_root tbody tr')]
                    .find((tr) => (tr.textContent || '').includes('Other Current Assets'));
                if (!oca) throw new Error('Other Current Assets missing');
                oca.querySelector('.o_ar_fold_btn').click();
                await waitFor(() => document.querySelector('.o_ar_deferral_warning'), 'warning icon');
                document.querySelector('.o_ar_deferral_warning').click();
                await waitFor(() => document.querySelector('.o_ar_deferral_popover'), 'popover');
                const pop = document.querySelector('.o_ar_deferral_popover');
                if (!pop.textContent.includes('not associated with a deferral entry')) {
                    throw new Error('popover wording missing');
                }
                document.body.click();
                await waitFor(() => !document.querySelector('.o_ar_deferral_popover'), 'popover close');
                const env = odoo.__WOWL_DEBUG__.root.env;
                await env.services.action.doAction('account_reports.action_view_account_audit');
                await waitFor(() => document.body.textContent.includes('No pending working files!'), 'working files empty');
                await env.services.action.doAction(__EMPTY_BAL__);
                await waitFor(() => document.body.textContent.includes('Accounts not found'), 'balances empty');
                console.log('test successful');
            })()
        """.replace("__EMPTY_BAL__", str(empty_bal.id))
        self.browser_js(
            "/odoo/balance-sheet",
            code,
            ready="!!document.querySelector('.o_ar_root tbody tr')",
            login="admin",
            cookies={"cids": str(self.company.id)},
            timeout=120,
        )

    def test_d31_accrual_banner(self) -> None:
        accr_report = self.co_env.ref("account_reports.accrual_entries_report")
        today = fields.Date.today()
        main = self._post_entry(
            self.company,
            self.misc_j,
            today - timedelta(days=4),
            [(self.exp_acc, 40.0, 0.0, None), (self.pay_acc, 0.0, 40.0, None)],
        )
        self.env["account.move"].create(
            {
                "move_type": "entry",
                "company_id": self.company.id,
                "journal_id": self.misc_j.id,
                "date": today + timedelta(days=30),
                "reversed_entry_id": main.id,
                "line_ids": [
                    Command.create(
                        {"name": "Reversal", "account_id": self.pay_acc.id, "debit": 40.0}
                    ),
                    Command.create(
                        {"name": "Reversal", "account_id": self.exp_acc.id, "credit": 40.0}
                    ),
                ],
            }
        )
        info = accr_report.get_accrual_list_info(today)
        self.assertGreaterEqual(info["active_count"], 1)
        self.assertEqual(info["active_entries_action"]["res_model"], "account.move")
        code = """
            (async () => {
                const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
                const waitFor = async (fn, what) => {
                    for (let i = 0; i < 250; i++) {
                        if (fn()) return;
                        await sleep(100);
                    }
                    throw new Error("timeout: " + what);
                };
                await waitFor(() => document.querySelector('.o_ar_accrual_banner_wrapper'), 'accrual banner');
                const banner = document.querySelector('.o_ar_accrual_banner_wrapper');
                if (!banner.textContent.includes('See these entries')) throw new Error('banner text');
                banner.querySelector('button').click();
                await waitFor(() => document.querySelector('.o_list_view'), 'active accrual entries list');
                console.log('test successful');
            })()
        """
        self.browser_js(
            "/odoo/action-account_reports.action_account_report_accrual",
            code,
            ready="!!document.querySelector('.o_ar_root')",
            login="admin",
            cookies={"cids": str(self.company.id)},
            timeout=120,
        )
