# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models

ASSET_TYPES = (
    "asset_receivable",
    "asset_cash",
    "asset_current",
    "asset_non_current",
    "asset_prepayments",
    "asset_fixed",
)
LIAB_EQ_TYPES = (
    "liability_payable",
    "liability_credit_card",
    "liability_current",
    "liability_non_current",
    "equity",
    "equity_unaffected",
)
INCOME_TYPES = ("income", "income_other")
EXPENSE_TYPES = ("expense", "expense_depreciation", "expense_direct_cost", "expense_other")


class CustomReportHandlerBase(models.AbstractModel):
    _name = "account.report.custom.handler"
    _description = "Abstract Custom Handler for Accounting Reports"

    def _custom_options_initializer(self, report, options: dict, previous_options=None) -> None:
        return None

    def _caret_options_initializer(self) -> dict:
        return {}

    def _custom_line_postprocessor(self, report, options: dict, lines: list[dict]) -> list[dict]:
        return lines

    def _customize_warnings(self, report, options: dict, warnings: list[dict]) -> None:
        return None

    def _custom_groupby_line_completer(self, report, options: dict, line_dict: dict) -> dict:
        return line_dict

    def _custom_unfold_all_batch_data_generator(
        self, report, options: dict, lines_to_expand: list
    ) -> dict:
        return {}

    def _get_custom_groupby_map(self) -> dict:
        return {}


class BalanceSheetHandler(models.AbstractModel):
    _name = "account.balance.sheet.report.handler"
    _inherit = ["account.report.custom.handler"]
    _description = "Balance Sheet Custom Handler"

    def _custom_options_initializer(self, report, options: dict, previous_options=None) -> None:
        options["highlight_negative"] = False

    def _report_custom_engine_current_earnings(
        self, report, options: dict, col_group: dict, expr
    ) -> float:
        dom = [("account_id.account_type", "in", INCOME_TYPES + EXPENSE_TYPES)]
        total, _cnt, _rows = report._fetch_aml_totals(dom, options, col_group, "from_fiscalyear")
        return -total

    def _report_custom_engine_prior_earnings(
        self, report, options: dict, col_group: dict, expr
    ) -> float:
        dom = [("account_id.account_type", "in", INCOME_TYPES + EXPENSE_TYPES)]
        total, _cnt, _rows = report._fetch_aml_totals(
            dom, options, col_group, "to_beginning_of_fiscalyear"
        )
        return -total

    def _report_custom_engine_cta(self, report, options: dict, col_group: dict, expr) -> float:
        if (
            len(options.get("company_ids") or []) <= 1
            or options.get("currency_translation") != "cta"
        ):
            return 0.0
        assets, _ca, _ra = report._fetch_aml_totals(
            [("account_id.account_type", "in", ASSET_TYPES)], options, col_group, "from_beginning"
        )
        liab_eq, _cl, _rl = report._fetch_aml_totals(
            [("account_id.account_type", "in", LIAB_EQ_TYPES)], options, col_group, "from_beginning"
        )
        pnl_all, _cp, _rp = report._fetch_aml_totals(
            [("account_id.account_type", "in", INCOME_TYPES + EXPENSE_TYPES)],
            options,
            col_group,
            "from_beginning",
        )
        return assets + liab_eq + pnl_all


class ProfitAndLossHandler(models.AbstractModel):
    _name = "account.profit.and.loss.report.handler"
    _inherit = ["account.report.custom.handler"]
    _description = "Profit and Loss Custom Handler"

    def _custom_options_initializer(self, report, options: dict, previous_options=None) -> None:
        options["highlight_negative"] = True


class CashFlowIndirectHandler(models.AbstractModel):
    _name = "account.cash.flow.indirect.report.handler"
    _inherit = ["account.report.custom.handler"]
    _description = "Indirect Cash Flow Statement Handler"

    def _report_custom_engine_net_profit(
        self, report, options: dict, col_group: dict, expr
    ) -> float:
        dom = [("account_id.account_type", "in", INCOME_TYPES + EXPENSE_TYPES)]
        total, _c, _r = report._fetch_aml_totals(dom, options, col_group, "strict_range")
        return -total

    def _report_custom_engine_depreciation(
        self, report, options: dict, col_group: dict, expr
    ) -> float:
        dom = [("account_id.account_type", "=", "expense_depreciation")]
        total, _c, _r = report._fetch_aml_totals(dom, options, col_group, "strict_range")
        return total

    def _report_custom_engine_wc_receivables(
        self, report, options: dict, col_group: dict, expr
    ) -> float:
        total, _c, _r = report._fetch_aml_totals(
            [("account_id.account_type", "=", "asset_receivable")],
            options,
            col_group,
            "strict_range",
        )
        return -total

    def _report_custom_engine_wc_payables(
        self, report, options: dict, col_group: dict, expr
    ) -> float:
        total, _c, _r = report._fetch_aml_totals(
            [("account_id.account_type", "in", ("liability_payable", "liability_credit_card"))],
            options,
            col_group,
            "strict_range",
        )
        return -total

    def _report_custom_engine_wc_other_assets(
        self, report, options: dict, col_group: dict, expr
    ) -> float:
        total, _c, _r = report._fetch_aml_totals(
            [("account_id.account_type", "in", ("asset_current", "asset_prepayments"))],
            options,
            col_group,
            "strict_range",
        )
        return -total

    def _report_custom_engine_wc_other_liabilities(
        self, report, options: dict, col_group: dict, expr
    ) -> float:
        total, _c, _r = report._fetch_aml_totals(
            [("account_id.account_type", "=", "liability_current")],
            options,
            col_group,
            "strict_range",
        )
        return -total

    def _report_custom_engine_investing(
        self, report, options: dict, col_group: dict, expr
    ) -> float:
        total, _c, _r = report._fetch_aml_totals(
            [("account_id.account_type", "in", ("asset_fixed", "asset_non_current"))],
            options,
            col_group,
            "strict_range",
        )
        return -total

    def _report_custom_engine_financing(
        self, report, options: dict, col_group: dict, expr
    ) -> float:
        total, _c, _r = report._fetch_aml_totals(
            [("account_id.account_type", "in", ("liability_non_current", "equity"))],
            options,
            col_group,
            "strict_range",
        )
        return -total

    def _report_custom_engine_cash_opening(
        self, report, options: dict, col_group: dict, expr
    ) -> float:
        total, _c, _r = report._fetch_aml_totals(
            [("account_id.account_type", "=", "asset_cash")],
            options,
            col_group,
            "to_beginning_of_period",
        )
        return total

    def _report_custom_engine_cash_closing(
        self, report, options: dict, col_group: dict, expr
    ) -> float:
        total, _c, _r = report._fetch_aml_totals(
            [("account_id.account_type", "=", "asset_cash")], options, col_group, "from_beginning"
        )
        return total


class CashFlowDirectHandler(models.AbstractModel):
    _name = "account.cash.flow.report.handler"
    _inherit = ["account.report.custom.handler"]
    _description = "Direct Cash Flow Statement Handler"

    def _classify_liquidity_flows(self, report, options: dict, col_group: dict) -> dict[str, float]:
        _t, _c, cash_rows = report._fetch_aml_totals(
            [("account_id.account_type", "=", "asset_cash")], options, col_group, "strict_range"
        )
        move_ids = list({r["move_id"] for r in cash_rows})
        flows = {
            "op_customers": 0.0,
            "op_suppliers": 0.0,
            "op_other": 0.0,
            "investing": 0.0,
            "financing": 0.0,
        }
        if not move_ids:
            return flows
        moves = self.env["account.move"].browse(move_ids)
        for mv in moves:
            cash_delta = sum(
                ln.balance for ln in mv.line_ids if ln.account_id.account_type == "asset_cash"
            )
            if abs(cash_delta) < 1e-9:
                continue
            counter_types = {
                ln.account_id.account_type
                for ln in mv.line_ids
                if ln.account_id.account_type != "asset_cash"
            }
            if "asset_fixed" in counter_types or "asset_non_current" in counter_types:
                flows["investing"] += cash_delta
            elif "liability_non_current" in counter_types or "equity" in counter_types:
                flows["financing"] += cash_delta
            elif "asset_receivable" in counter_types or "income" in counter_types:
                flows["op_customers"] += cash_delta
            elif (
                "liability_payable" in counter_types
                or "expense" in counter_types
                or "expense_direct_cost" in counter_types
            ):
                flows["op_suppliers"] += cash_delta
            else:
                flows["op_other"] += cash_delta
        return flows

    def _report_custom_engine_opening(self, report, options: dict, col_group: dict, expr) -> float:
        val, _c, _r = report._fetch_aml_totals(
            [("account_id.account_type", "=", "asset_cash")],
            options,
            col_group,
            "to_beginning_of_period",
        )
        return val

    def _report_custom_engine_op_customers(
        self, report, options: dict, col_group: dict, expr
    ) -> float:
        return self._classify_liquidity_flows(report, options, col_group)["op_customers"]

    def _report_custom_engine_op_suppliers(
        self, report, options: dict, col_group: dict, expr
    ) -> float:
        return self._classify_liquidity_flows(report, options, col_group)["op_suppliers"]

    def _report_custom_engine_op_other(self, report, options: dict, col_group: dict, expr) -> float:
        return self._classify_liquidity_flows(report, options, col_group)["op_other"]

    def _report_custom_engine_investing(
        self, report, options: dict, col_group: dict, expr
    ) -> float:
        return self._classify_liquidity_flows(report, options, col_group)["investing"]

    def _report_custom_engine_financing(
        self, report, options: dict, col_group: dict, expr
    ) -> float:
        return self._classify_liquidity_flows(report, options, col_group)["financing"]

    def _report_custom_engine_closing(self, report, options: dict, col_group: dict, expr) -> float:
        val, _c, _r = report._fetch_aml_totals(
            [("account_id.account_type", "=", "asset_cash")], options, col_group, "from_beginning"
        )
        return val


class ExecutiveSummaryHandler(models.AbstractModel):
    _name = "account.executive.summary.report.handler"
    _inherit = ["account.report.custom.handler"]
    _description = "Executive Summary KPI Handler"

    def _report_custom_engine_cash_received(
        self, report, options: dict, col_group: dict, expr
    ) -> float:
        _t, _c, rows = report._fetch_aml_totals(
            [("account_id.account_type", "=", "asset_cash")], options, col_group, "strict_range"
        )
        return sum(r["debit"] for r in rows)

    def _report_custom_engine_cash_spent(
        self, report, options: dict, col_group: dict, expr
    ) -> float:
        _t, _c, rows = report._fetch_aml_totals(
            [("account_id.account_type", "=", "asset_cash")], options, col_group, "strict_range"
        )
        return sum(r["credit"] for r in rows)
