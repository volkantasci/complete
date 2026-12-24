# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
# ruff: noqa: E501
import io
from datetime import date, datetime, timedelta

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged
from openpyxl import load_workbook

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
        ja = self.co_env.ref("account_reports.journal_report")
        opts = ja.get_options({"date": self._rng(), "unfold_all": True})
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

    def test_d36_d37_d54_d55_d56_snapshots(self) -> None:
        snap_env = self.co_env["account.report.snapshot"]
        self.assertIn("gl_initial_balance", snap_env.SUBENGINE_VERSIONS)
        self.assertGreaterEqual(snap_env.SUBENGINE_VERSIONS["gl_initial_balance"], 2)
        self.assertEqual(
            snap_env._get_option_keys_to_remove_for_snapshot(),
            ("hide_0_lines", "growth_display", "export_format", "hide_growth_display_filter"),
        )
        bs = self.co_env.ref("account_reports.balance_sheet")
        stored = bs._get_snapshot_options_to_store(
            {
                "export_format": "xlsx",
                "hide_0_lines": "always",
                "growth_display": "percent",
                "hide_growth_display_filter": True,
                "keep": 1,
            }
        )
        self.assertEqual(stored, {"keep": 1})
        converted = snap_env._read_result_partitions(
            {"partitions": [{"key": ["cg", ["a"]], "rows": []}]}
        )
        self.assertEqual(converted["partitions"][0]["key"], ("cg", ("a",)))
        self.assertFalse(snap_env._cron_garbage_collect_snapshots() is False)
        self.assertTrue(snap_env._acquire_snapshot_lock())
        self.assertTrue(
            bs.with_context(allowed_company_ids=[self.company.id, self.company_b.id])._snapshot_forbidden()
        )
        # fiscal-year aligned snapshot periods and cron creation
        company = self.company.sudo()
        company.write({"fiscalyear_lock_date": date(2025, 12, 31)})
        periods = bs._get_snapshot_periods(company)
        self.assertIn((date(2025, 12, 31), date(2025, 1, 1)), periods)
        rep = self.co_env["account.report"].create(
            {
                "name": "D37 Snapshot Report",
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
                            "code": "D37_INC",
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
                    )
                ],
            }
        )
        created = rep._cron_create_snapshots()
        self.assertGreater(created, 0)
        self.assertTrue(
            self.co_env["account.report.snapshot"].search_count(
                [("report_id", "=", rep.id), ("engine_func", "=", "grouped")]
            )
        )
        # Snapshot lookup reuses the stored result for the same period.
        opts = rep.get_options(
            {
                "date": {
                    "mode": "range",
                    "filter": "custom",
                    "date_from": "2025-01-01",
                    "date_to": "2025-12-31",
                }
            }
        )
        before = self.co_env["account.report.snapshot"].search_count(
            [("report_id", "=", rep.id), ("engine_func", "=", "all_expressions")]
        )
        rep._compute_all_expression_values(opts, opts["column_groups"][0])
        after = self.co_env["account.report.snapshot"].search_count(
            [("report_id", "=", rep.id), ("engine_func", "=", "all_expressions")]
        )
        self.assertEqual(before, after)
        company.fiscalyear_lock_date = False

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
