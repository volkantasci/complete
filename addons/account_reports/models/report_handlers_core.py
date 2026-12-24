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
    "equity_retained",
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
        options["show_deferred_account_warning"] = True

    def _report_custom_engine_current_earnings(
        self, report, options: dict, col_group: dict, expr
    ) -> float:
        dom = [
            (
                "account_id.account_type",
                "in",
                INCOME_TYPES
                + EXPENSE_TYPES
                + ("equity_unaffected", "equity_retained"),
            )
        ]
        total, _cnt, _rows = report._fetch_aml_totals(dom, options, col_group, "from_fiscalyear")
        return -total

    def _report_custom_engine_prior_earnings(
        self, report, options: dict, col_group: dict, expr
    ) -> float:
        dom = [
            (
                "account_id.account_type",
                "in",
                INCOME_TYPES
                + EXPENSE_TYPES
                + ("equity_unaffected", "equity_retained"),
            )
        ]
        total, _cnt, _rows = report._fetch_aml_totals(
            dom, options, col_group, "to_beginning_of_fiscalyear"
        )
        return -total

    def _get_cta_account_types(self) -> tuple[str, ...]:
        return LIAB_EQ_TYPES + INCOME_TYPES + EXPENSE_TYPES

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
        flows = {
            "op_customers": 0.0,
            "op_suppliers": 0.0,
            "op_other": 0.0,
            "investing": 0.0,
            "financing": 0.0,
        }
        cids = list(options.get("company_ids") or self.env.companies.ids)
        if not cids:
            return flows
        d_from, d_to = report._resolve_date_scope(col_group["date"], "strict_range")
        self.env.flush_all()
        cr = self.env.cr
        cr.execute(
            """
            WITH partials AS (
                SELECT apr.debit_move_id AS line_id, apr.amount AS amount
                  FROM account_partial_reconcile apr
                  JOIN account_move_line aml ON aml.id = apr.debit_move_id
                 WHERE aml.company_id = ANY(%(cids)s)
                UNION ALL
                SELECT apr.credit_move_id AS line_id, apr.amount AS amount
                  FROM account_partial_reconcile apr
                  JOIN account_move_line aml ON aml.id = apr.credit_move_id
                 WHERE aml.company_id = ANY(%(cids)s)
            ),
            recon AS (
                SELECT line_id, SUM(amount) AS reconciled
                  FROM partials
                 GROUP BY line_id
            ),
            per_move_account AS (
                SELECT aml.move_id,
                       aml.account_id,
                       SUM(aml.balance) AS total_balance,
                       SUM(COALESCE(r.reconciled, 0.0)) AS reconciled
                  FROM account_move_line aml
                  LEFT JOIN recon r ON r.line_id = aml.id
                  JOIN account_move am ON am.id = aml.move_id
                 WHERE aml.company_id = ANY(%(cids)s)
                   AND aml.parent_state = %(state)s
                   AND aml.display_type NOT IN ('line_section', 'line_subsection', 'line_note')
                   AND am.date >= %(d_from)s AND am.date <= %(d_to)s
                   AND aml.account_id IN (
                         SELECT id FROM account_account
                          WHERE account_type NOT IN ('asset_cash'))
                 GROUP BY aml.move_id, aml.account_id
            ),
            move_totals AS (
                SELECT move_id, SUM(total_balance) AS move_total
                  FROM per_move_account
                 GROUP BY move_id
            )
            SELECT pma.move_id, pma.account_id, pma.total_balance, pma.reconciled,
                   mt.move_total, aa.account_type, aj.code AS journal_code, aj.name AS journal_name
              FROM per_move_account pma
              JOIN move_totals mt ON mt.move_id = pma.move_id
              JOIN account_account aa ON aa.id = pma.account_id
              JOIN account_move_line aml2
                ON aml2.move_id = pma.move_id AND aml2.account_id = pma.account_id
              JOIN account_journal aj ON aj.id = aml2.journal_id
             WHERE mt.move_total != 0
               AND pma.reconciled != 0
            """,
            {
                "cids": cids,
                "state": "draft" if options.get("all_entries") else "posted",
                "d_from": d_from,
                "d_to": d_to,
            },
        )
        for _mid, _aid, total_bal, reconciled, _move_total, acc_type, _jc, _jn in cr.fetchall():
            ratio = (reconciled / total_bal) if abs(total_bal) > 1e-9 else 0.0
            if abs(total_bal) <= 1e-9 and reconciled:
                val = -reconciled
            else:
                val = total_bal * ratio
            if acc_type in ("asset_fixed", "asset_non_current"):
                flows["investing"] += val
            elif acc_type in (
                "liability_non_current",
                "equity",
                "equity_unaffected",
                "equity_retained",
            ):
                flows["financing"] += val
            elif acc_type in ("asset_receivable", "income", "income_other"):
                flows["op_customers"] += val
            elif acc_type in (
                "liability_payable",
                "expense",
                "expense_direct_cost",
                "expense_depreciation",
            ):
                flows["op_suppliers"] += val
            else:
                flows["op_other"] += val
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
