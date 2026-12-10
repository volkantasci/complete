# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date, timedelta

from dateutil.relativedelta import relativedelta
from odoo import _, api, fields, models
from odoo.tools import date_utils

CTA_ACCOUNT_TYPES = (
    "equity",
    "equity_unaffected",
    "income",
    "income_other",
    "expense",
    "expense_direct_cost",
    "expense_depreciation",
    "expense_other",
)

INCOME_TYPES = ("income", "income_other")
EXPENSE_TYPES = ("expense", "expense_direct_cost", "expense_depreciation", "expense_other")
PNL_TYPES = INCOME_TYPES + EXPENSE_TYPES

ROUNDING_UNITS = [
    ("decimals", "In .{sym}", 1.0, 2),
    ("units", "In {sym}", 1.0, 0),
    ("thousands", "In k{sym}", 1000.0, 1),
    ("millions", "In M{sym}", 1_000_000.0, 2),
]

BALANCE_SHEET_SPEC = [
    ("hdr_assets", "ASSETS", "section", None, 1),
    ("sub_cur_assets", "Current Assets", "sub_header", None, 1),
    ("bs_cash", "Bank and Cash Accounts", "accounts", ("asset_cash",), 1),
    ("bs_recv", "Receivables", "accounts", ("asset_receivable",), 1),
    ("bs_curr", "Current Assets", "accounts", ("asset_current",), 1),
    ("bs_prep", "Prepayments", "accounts", ("asset_prepayments",), 1),
    (
        "tot_cur_assets",
        "Total Current Assets",
        "subtotal",
        ("bs_cash", "bs_recv", "bs_curr", "bs_prep"),
        1,
    ),
    ("bs_fixed", "Plus Fixed Assets", "accounts", ("asset_fixed",), 1),
    ("bs_non_curr", "Plus Non-current Assets", "accounts", ("asset_non_current",), 1),
    ("tot_assets", "Total ASSETS", "total", ("tot_cur_assets", "bs_fixed", "bs_non_curr"), 1),
    ("hdr_liab", "LIABILITIES", "section", None, -1),
    ("sub_cur_liab", "Current Liabilities", "sub_header", None, -1),
    ("bs_cur_liab", "Current Liabilities", "accounts", ("liability_current",), -1),
    ("bs_pay", "Payables", "accounts", ("liability_payable",), -1),
    ("bs_cc", "Credit Cards", "accounts", ("liability_credit_card",), -1),
    (
        "tot_cur_liab",
        "Total Current Liabilities",
        "subtotal",
        ("bs_cur_liab", "bs_pay", "bs_cc"),
        -1,
    ),
    ("bs_non_cur_liab", "Plus Non-current Liabilities", "accounts", ("liability_non_current",), -1),
    ("tot_liab", "Total LIABILITIES", "total", ("tot_cur_liab", "bs_non_cur_liab"), -1),
    ("hdr_equity", "EQUITY (& EARNINGS)", "section", None, -1),
    ("bs_eq", "Equity", "accounts", ("equity",), -1),
    ("sub_earnings", "Earnings", "sub_header", None, -1),
    ("bs_curr_earn", "Current Year Unallocated Earnings", "curr_earnings", PNL_TYPES, -1),
    (
        "bs_prev_earn",
        "Previous Years Unallocated Earnings",
        "prev_earnings",
        ("equity_unaffected",),
        -1,
    ),
    ("tot_earn", "Total Earnings", "subtotal", ("bs_curr_earn", "bs_prev_earn"), -1),
    ("sub_oci", "Other Comprehensive Income", "sub_header", None, -1),
    ("bs_cta", "Cumulative Translation Adjustments", "cta", CTA_ACCOUNT_TYPES, -1),
    ("tot_oci", "Total Other Comprehensive Income", "subtotal", ("bs_cta",), -1),
    ("tot_equity", "Total EQUITY (& EARNINGS)", "total", ("bs_eq", "tot_earn", "tot_oci"), -1),
]

PNL_SPEC = [
    ("pl_rev", "Revenue", "accounts", ("income",), -1),
    ("pl_cogs", "Costs of Revenue", "accounts", ("expense_direct_cost",), 1),
    ("pl_gp", "Gross Profit", "band_formula", (("pl_rev", 1), ("pl_cogs", -1)), 1),
    ("pl_opex", "Operating Expenses", "accounts", ("expense", "expense_depreciation"), 1),
    ("pl_opinc", "Operating Income (or Loss)", "band_formula", (("pl_gp", 1), ("pl_opex", -1)), 1),
    ("pl_oth_inc", "Other Income", "accounts", ("income_other",), -1),
    ("pl_oth_exp", "Other Expenses", "accounts", ("expense_other",), 1),
    (
        "pl_net",
        "Net Profit",
        "band_formula",
        (("pl_opinc", 1), ("pl_oth_inc", 1), ("pl_oth_exp", -1)),
        1,
    ),
]


def _format_money(amount, currency, rounding_key="decimals"):
    symbol = currency.symbol or currency.name or "€"
    position = currency.position or "after"
    scale, digits = 1.0, 2
    for key, _tmpl, sc, dg in ROUNDING_UNITS:
        if key == rounding_key:
            scale, digits = sc, dg
            break
    val = (amount or 0.0) / scale
    if abs(val) < (0.5 * (10 ** (-digits)) if digits > 0 else 0.5):
        val = 0.0
    num_str = f"{val:,.{digits}f}"
    if position == "before":
        return f"-{symbol}{num_str[1:]}" if num_str.startswith("-") else f"{symbol}{num_str}"
    return f"{num_str} {symbol}"


class AccountReportLine(models.Model):
    _inherit = "account.report.line"

    def _get_groupby(self, options):
        self.ensure_one()
        raw = (self.groupby or "").strip()
        parts = [p.strip() for p in raw.split(",") if p.strip()]
        if (
            options
            and options.get("consolidation")
            and "account_id" in parts
            and "account_code" not in parts
        ):
            idx = parts.index("account_id")
            parts.insert(idx, "account_code")
        return ",".join(parts)


class AccountReport(models.Model):
    _inherit = "account.report"

    consolidation_report_kind = fields.Selection(
        selection=[
            ("balance_sheet", "Balance Sheet"),
            ("profit_and_loss", "Profit and Loss"),
            ("trial_balance", "Trial Balance"),
            ("general_ledger", "General Ledger"),
        ],
        string="Statement Kind",
    )

    def _detect_report_kind(self):
        self.ensure_one()
        if self.consolidation_report_kind:
            return self.consolidation_report_kind
        lname = (self.name or "").lower()
        if "profit" in lname or "loss" in lname:
            return "profit_and_loss"
        if "trial" in lname:
            return "trial_balance"
        if "general ledger" in lname:
            return "general_ledger"
        return "balance_sheet"

    def _report_groups_by_account(self):
        self.ensure_one()
        if self._detect_report_kind() in (
            "balance_sheet",
            "profit_and_loss",
            "trial_balance",
            "general_ledger",
        ):
            return True
        if "account_id" in (self.groupby or ""):
            return True
        return any("account_id" in (line.groupby or "") for line in self.line_ids)

    def _init_options_consolidation(self, options, previous_options=None):
        self.ensure_one()
        prev = previous_options or {}
        selected_companies = self.env.companies
        multi_company = len(selected_companies) > 1
        show = bool(multi_company and self._report_groups_by_account())
        options["show_consolidation"] = show
        prev_multi = prev.get("companies_count")
        if not show:
            options["consolidation"] = False
        elif prev_multi is None or prev_multi <= 1:
            options["consolidation"] = True
        elif "consolidation" in prev:
            options["consolidation"] = bool(prev["consolidation"])
        else:
            options["consolidation"] = True
        options["companies_count"] = len(selected_companies)
        options["selected_company_ids"] = selected_companies.ids
        options["company_names_label"] = ", ".join(selected_companies.mapped("name"))
        options["multi_currency_consolidation"] = len(selected_companies.currency_id) > 1
        options["currency_translation"] = (
            prev.get("currency_translation") or self.currency_translation or "cta"
        )
        # Auto-select consolidation variant if defined when entering multi-company mode
        variants = self.variant_report_ids | (
            self.root_report_id.variant_report_ids if self.root_report_id else self.browse()
        )
        if multi_company and (prev_multi is None or prev_multi <= 1):
            cons_var = variants.filtered(lambda r: r.availability_condition == "consolidation")[:1]
            if cons_var:
                options["recommended_variant_id"] = cons_var.id

    def _init_options_horizontal_groups(self, options, previous_options=None):
        self.ensure_one()
        if not self.consolidation_report_kind:
            return super()._init_options_horizontal_groups(options, previous_options or {})
        prev = previous_options or {}
        groups = self.horizontal_group_ids
        if not groups and self.root_report_id:
            groups = self.root_report_id.horizontal_group_ids
        options["available_horizontal_groups"] = [
            {"id": grp.id, "name": grp.name} for grp in groups
        ]
        prev_hg = prev.get("selected_horizontal_group_id")
        if prev_hg and prev_hg in groups.ids:
            selected_id = prev_hg
        else:
            selected_id = False
        options["selected_horizontal_group_id"] = selected_id
        has_comparison = bool(
            options.get("comparison", {}).get("filter", "no_comparison") != "no_comparison"
        )
        if selected_id:
            grp = self.env["account.report.horizontal.group"].browse(selected_id)
            options["selected_horizontal_group_name"] = grp.name
            options["show_horizontal_group_total"] = len(grp.rule_ids) == 1 and not has_comparison
        else:
            options["selected_horizontal_group_name"] = _("None")
            options["show_horizontal_group_total"] = False

    def _init_options_dates(self, options, previous_options=None):
        self.ensure_one()
        if not self.consolidation_report_kind:
            return super()._init_options_dates(options, previous_options or {})
        prev_date = (previous_options or {}).get("date") or {}
        kind = self._detect_report_kind()
        today = fields.Date.context_today(self)
        mode = "range" if kind != "balance_sheet" else "single"
        default_filter = (
            "this_year"
            if kind == "profit_and_loss"
            else ("this_month" if kind in ("trial_balance", "general_ledger") else "today")
        )
        filt = prev_date.get("filter") or default_filter
        if filt == "custom" and prev_date.get("date_to"):
            d_to = fields.Date.to_date(prev_date["date_to"])
            d_from = (
                fields.Date.to_date(prev_date["date_from"])
                if prev_date.get("date_from")
                else date_utils.start_of(d_to, "year")
            )
            label = (
                f"{d_from.strftime('%m/%d/%Y')} - {d_to.strftime('%m/%d/%Y')}"
                if mode == "range"
                else f"As of {d_to.strftime('%m/%d/%Y')}"
            )
        elif filt == "this_year":
            d_from = date(today.year, 1, 1)
            d_to = date(today.year, 12, 31)
            label = str(today.year) if mode == "range" else f"As of {d_to.strftime('%m/%d/%Y')}"
        elif filt == "last_year":
            d_from = date(today.year - 1, 1, 1)
            d_to = date(today.year - 1, 12, 31)
            label = str(today.year - 1) if mode == "range" else f"As of {d_to.strftime('%m/%d/%Y')}"
        elif filt == "this_month":
            d_from = date_utils.start_of(today, "month")
            d_to = date_utils.end_of(today, "month")
            label = (
                today.strftime("%b %Y") if mode == "range" else f"As of {d_to.strftime('%m/%d/%Y')}"
            )
        elif filt == "last_month":
            ref = today - relativedelta(months=1)
            d_from = date_utils.start_of(ref, "month")
            d_to = date_utils.end_of(ref, "month")
            label = (
                ref.strftime("%b %Y") if mode == "range" else f"As of {d_to.strftime('%m/%d/%Y')}"
            )
        elif filt == "this_quarter":
            d_from = date_utils.start_of(today, "quarter")
            d_to = date_utils.end_of(today, "quarter")
            q_num = (today.month - 1) // 3 + 1
            label = (
                f"Q{q_num} {today.year}"
                if mode == "range"
                else f"As of {d_to.strftime('%m/%d/%Y')}"
            )
        else:
            # today / as-of
            d_to = today
            d_from = date(today.year, 1, 1)
            label = (
                f"As of {d_to.strftime('%m/%d/%Y')}" if mode == "single" else f"YTD {today.year}"
            )
        options["date"] = {
            "mode": mode,
            "filter": filt,
            "date_from": str(d_from),
            "date_to": str(d_to),
            "string": label,
        }

    def get_options(self, previous_options=None):
        self.ensure_one()
        if not self.consolidation_report_kind:
            return super().get_options(previous_options)
        prev = previous_options or {}
        options = {
            "report_id": self.id,
            "report_name": self.name,
            "report_kind": self._detect_report_kind(),
            "search_bar": bool(
                self.search_bar or self._detect_report_kind() in ("trial_balance", "general_ledger")
            ),
            "all_entries": bool(prev.get("all_entries", False)),
            "unfold_all": bool(prev.get("unfold_all", False)),
            "unfolded_lines": list(prev.get("unfolded_lines") or []),
            "hide_0_lines": bool(prev.get("hide_0_lines", False)),
            "split_horizontally": bool(prev.get("split_horizontally", False)),
            "filter_search_bar": (prev.get("filter_search_bar") or "").strip(),
            "rounding_unit": prev.get("rounding_unit") or "decimals",
            "dismissed_cta_warning": bool(prev.get("dismissed_cta_warning", False)),
        }
        self._init_options_dates(options, prev)

        prev_cmp = prev.get("comparison") or {}
        cmp_filter = prev_cmp.get("filter") or "no_comparison"
        cmp_count = max(1, min(3, int(prev_cmp.get("number_period") or 1)))
        options["comparison"] = {
            "filter": cmp_filter,
            "number_period": cmp_count,
            "string": {
                "no_comparison": _("Comparison"),
                "previous_period": _("Previous Period"),
                "same_last_year": _("Same Period Last Year"),
            }.get(cmp_filter, _("Comparison")),
        }

        ledgers = self.env["account.journal.group"].search([], order="sequence asc, id asc")
        selected_ledger_ids = [
            lid for lid in (prev.get("selected_ledger_ids") or []) if lid in ledgers.ids
        ]
        options["available_ledgers"] = [{"id": ldg.id, "name": ldg.name} for ldg in ledgers]
        options["selected_ledger_ids"] = selected_ledger_ids
        if not selected_ledger_ids:
            options["ledgers_label"] = _("All Ledgers")
        else:
            sel_names = ledgers.filtered(lambda ldg: ldg.id in selected_ledger_ids).mapped("name")
            options["ledgers_label"] = ", ".join(sel_names)

        self._init_options_consolidation(options, prev)
        self._init_options_horizontal_groups(options, prev)

        currency = self.env.company.currency_id
        sym = currency.symbol or currency.name or "€"
        options["currency_symbol"] = sym
        options["rounding_units"] = [
            {"key": key, "label": tmpl.format(sym=sym)} for key, tmpl, _sc, _dg in ROUNDING_UNITS
        ]
        options["rounding_unit_label"] = next(
            (u["label"] for u in options["rounding_units"] if u["key"] == options["rounding_unit"]),
            f"In .{sym}",
        )
        # Available report variants if any
        root = self.root_report_id or self
        all_vars = (root | root.variant_report_ids).sorted("sequence")
        options["available_variants"] = (
            [{"id": r.id, "name": r.name} for r in all_vars] if len(all_vars) > 1 else []
        )
        entry_str = _("With Draft Entries") if options["all_entries"] else _("Posted Entries")
        options["extra_options_label"] = f"{entry_str}, {_('Accrual Basis')}"
        return options

    def _inject_account_names_for_consolidation(self, lines):
        """Enrich account_code-grouped lines with '<active_company_code> <active_company_name>'."""
        active_company = self.env.company
        parent_accounts = (
            self.env["account.account"]
            .with_company(active_company)
            .sudo()
            .search([("company_ids", "in", active_company.id)])
        )
        code_to_name = {
            acc.with_company(active_company).code: acc.with_company(active_company).name
            for acc in parent_accounts
            if acc.with_company(active_company).code
        }
        for line in lines:
            code = line.get("account_code")
            if code and code in code_to_name:
                line["name"] = f"{code} {code_to_name[code]}"
        return lines

    def _build_base_aml_domain(self, options, date_from=None, date_to=None, strict_before=None):
        domain = [("company_id", "in", self.env.companies.ids)]
        if options.get("all_entries"):
            domain.append(("parent_state", "in", ("posted", "draft")))
        else:
            domain.append(("parent_state", "=", "posted"))
        if strict_before:
            domain.append(("date", "<", str(strict_before)))
        else:
            if date_from:
                domain.append(("date", ">=", str(date_from)))
            if date_to:
                domain.append(("date", "<=", str(date_to)))
        ledger_ids = options.get("selected_ledger_ids") or []
        if ledger_ids:
            domain.append(("journal_id.journal_group_id", "in", ledger_ids))
        return domain

    def _query_aml_rows(self, domain, date_from, date_to, currency_translation="cta"):
        """Fetch consolidated journal-item tuples via Odoo 20 CE's SQL consolidation mixin."""
        ctx = {
            "allowed_company_ids": self.env.companies.ids,
            "currency_translation": currency_translation,
            "date_from": str(date_from) if date_from else False,
            "date_to": str(date_to) if date_to else str(fields.Date.context_today(self)),
        }
        aml_env = self.env["account.move.line"].with_context(**ctx).sudo()
        query = aml_env._search(domain)
        t = query.table
        sql = query.select(
            t.id,
            t.account_id,
            t.company_id,
            t.journal_id.journal_group_id,
            t.date,
            t.partner_id,
            t.currency_id,
            t.amount_currency,
            t.move_id,
            t.name,
            t.consolidation_rate,
            t.consolidation_debit,
            t.consolidation_credit,
            t.consolidation_balance,
            t.cta_value,
        )
        raw_rows = aml_env.env.execute_query(sql)
        return [
            {
                "id": r[0],
                "account_id": r[1],
                "company_id": r[2],
                "journal_group_id": r[3],
                "date": r[4],
                "partner_id": r[5],
                "currency_id": r[6],
                "amount_currency": float(r[7] or 0.0),
                "move_id": r[8],
                "label": r[9] or "",
                "rate": float(r[10] if r[10] is not None else 1.0),
                "debit": float(r[11] or 0.0),
                "credit": float(r[12] or 0.0),
                "balance": float(r[13] or 0.0),
                "cta_value": float(r[14] or 0.0),
            }
            for r in raw_rows
        ]

    def _compute_cumulative_translation_adjustment(self, options, date_scope, extra_domain=None):
        """Return {'balance', 'debit', 'credit'} = -SUM(cta_value) across CTA account types."""
        self.ensure_one()
        translation = options.get("currency_translation") or self.currency_translation or "cta"
        if translation != "cta" or len(self.env.companies.currency_id) <= 1:
            return {"balance": 0.0, "debit": 0.0, "credit": 0.0}
        d_from = date_scope.get("date_from")
        d_to = date_scope.get("date_to") or str(fields.Date.context_today(self))
        strict_before = date_scope.get("strict_before")
        domain = self._build_base_aml_domain(
            options,
            date_from=date_scope.get("filter_date_from"),
            date_to=d_to if not strict_before else None,
            strict_before=strict_before,
        )
        domain.append(("account_id.account_type", "in", list(CTA_ACCOUNT_TYPES)))
        if extra_domain:
            domain.extend(extra_domain)
        rows = self._query_aml_rows(
            domain, date_from=d_from, date_to=d_to, currency_translation="cta"
        )
        raw_cta = sum(r["cta_value"] for r in rows)
        balance = -raw_cta
        return {
            "balance": balance,
            "debit": balance if balance > 0 else 0.0,
            "credit": -balance if balance < 0 else 0.0,
        }

    def _compute_cumulative_translation_adjustment_lines(self, options, date_scope):
        self.ensure_one()
        totals = self._compute_cumulative_translation_adjustment(options, date_scope)
        currency = self.env.company.currency_id
        rk = options.get("rounding_unit", "decimals")
        return {
            "id": "line_cta",
            "name": _("Cumulative Translation Adjustments"),
            "level": 2,
            "unfoldable": False,
            "is_cta": True,
            "raw_balance": totals["balance"],
            "raw_debit": totals["debit"],
            "raw_credit": totals["credit"],
            "formatted_balance": _format_money(totals["balance"], currency, rk),
        }

    def _resolve_account_metadata(self, account_ids, consolidation_enabled):
        """Preload account types, codes, and merged consolidation keys/labels."""
        active_company = self.env.company
        companies = self.env.companies
        accounts = self.env["account.account"].sudo().browse(sorted(set(account_ids)))
        parent_accounts = (
            self.env["account.account"]
            .with_company(active_company)
            .sudo()
            .search([("company_ids", "in", active_company.id)])
        )
        parent_code_to_acc = {}
        for p_acc in parent_accounts:
            p_code = p_acc.with_company(active_company).code
            if p_code:
                parent_code_to_acc[p_code] = (p_code, p_acc.with_company(active_company).name)

        acc_types = {acc.id: acc.account_type for acc in accounts}
        code_cache = {}
        for comp in companies:
            acc_c = accounts.with_company(comp)
            for acc in acc_c:
                code_cache[(acc.id, comp.id)] = (acc.code or "", acc.name or "")

        def resolve(acc_id, comp_id):
            sub_code, sub_name = code_cache.get((acc_id, comp_id), ("", ""))
            if not consolidation_enabled:
                label = f"{sub_code} {sub_name}".strip() or _("Undefined")
                return f"acc_{acc_id}", sub_code, label
            parent_code, parent_name = code_cache.get((acc_id, active_company.id), ("", ""))
            if parent_code:
                return f"code_{parent_code}", parent_code, f"{parent_code} {parent_name}".strip()
            if sub_code and sub_code in parent_code_to_acc:
                mc, mn = parent_code_to_acc[sub_code]
                return f"code_{mc}", mc, f"{mc} {mn}".strip()
            if sub_code:
                return f"code_{sub_code}", sub_code, f"{sub_code} {sub_name}".strip()
            return "code___undefined__", "", _("Undefined")

        return acc_types, resolve

    def _build_column_slices(self, options):
        """Return list of column-slice dicts describing horizontal groups or comparison periods."""
        d_from = fields.Date.to_date(options["date"]["date_from"])
        d_to = fields.Date.to_date(options["date"]["date_to"])
        cmp_filter = options["comparison"]["filter"]
        hg_id = options.get("selected_horizontal_group_id")

        if hg_id and cmp_filter == "no_comparison":
            grp = self.env["account.report.horizontal.group"].browse(hg_id)
            levels = grp._get_header_levels_data()
            if levels:
                field_name, records = levels[0]
                slices = []
                for rec in records:
                    slices.append(
                        {
                            "key": f"hg_{field_name}_{rec.id}",
                            "label": rec.display_name,
                            "date_from": d_from,
                            "date_to": d_to,
                            "field_name": field_name,
                            "record_id": rec.id,
                            "is_total": False,
                        }
                    )
                if options.get("show_horizontal_group_total") and slices:
                    slices.append(
                        {
                            "key": "hg_total",
                            "label": _("Total"),
                            "date_from": d_from,
                            "date_to": d_to,
                            "field_name": None,
                            "record_id": None,
                            "is_total": True,
                        }
                    )
                if slices:
                    return slices

        # Single or comparison period columns
        slices = [
            {
                "key": "period_0",
                "label": options["date"]["string"],
                "date_from": d_from,
                "date_to": d_to,
                "field_name": None,
                "record_id": None,
                "is_total": False,
            }
        ]
        if cmp_filter in ("previous_period", "same_last_year"):
            count = options["comparison"]["number_period"]
            delta_days = (d_to - d_from).days + 1
            for idx in range(1, count + 1):
                if cmp_filter == "same_last_year":
                    p_from = d_from - relativedelta(years=idx)
                    p_to = d_to - relativedelta(years=idx)
                elif options["date"]["mode"] == "single":
                    p_to = d_to - relativedelta(months=idx)
                    p_from = date(p_to.year, 1, 1)
                else:
                    p_to = d_from - timedelta(days=1 + (idx - 1) * delta_days)
                    p_from = p_to - timedelta(days=delta_days - 1)
                lbl = (
                    f"As of {p_to.strftime('%m/%d/%Y')}"
                    if options["date"]["mode"] == "single"
                    else f"{p_from.strftime('%b %Y')}"
                    if p_from.month == p_to.month and p_from.year == p_to.year
                    else f"{p_from.year}"
                    if p_from.month == 1 and p_from.day == 1 and p_to.month == 12 and p_to.day == 31
                    else f"{p_from.strftime('%m/%d/%Y')} - {p_to.strftime('%m/%d/%Y')}"
                )
                slices.append(
                    {
                        "key": f"period_{idx}",
                        "label": lbl,
                        "date_from": p_from,
                        "date_to": p_to,
                        "field_name": None,
                        "record_id": None,
                        "is_total": False,
                    }
                )
        return slices

    def _row_matches_slice(self, row, sl):
        fname = sl.get("field_name")
        if not fname:
            return True
        if fname == "company_id":
            return row["company_id"] == sl["record_id"]
        if fname == "journal_group_id":
            return row["journal_group_id"] == sl["record_id"]
        return True

    def _make_cell(self, *args, **kwargs):
        if self and not self[:1].consolidation_report_kind:
            return super()._make_cell(*args, **kwargs)
        value, currency = args[0], args[1]
        rk = args[2] if len(args) > 2 else kwargs.get("rk", "decimals")
        col_idx = args[3] if len(args) > 3 else kwargs.get("col_idx", 0)
        is_muted_zero = args[4] if len(args) > 4 else kwargs.get("is_muted_zero", True)
        val = round(float(value or 0.0), 2)
        if abs(val) < 0.005:
            val = 0.0
        return {
            "value": val,
            "formatted": _format_money(val, currency, rk),
            "is_zero": val == 0.0 and is_muted_zero,
            "is_negative": val < 0,
            "alt": bool(col_idx % 2 == 1),
        }

    def _build_statement_lines(self, options, spec, is_balance_sheet=True):
        currency = self.env.company.currency_id
        rk = options.get("rounding_unit", "decimals")
        translation = options.get("currency_translation", "cta")
        consolidate = bool(options.get("consolidation"))
        unfold_all = bool(options.get("unfold_all"))
        unfolded_set = set(options.get("unfolded_lines") or [])
        hide_zero = bool(options.get("hide_0_lines"))
        slices = self._build_column_slices(options)
        non_total_slices = [s for s in slices if not s["is_total"]]

        # Query once per unique (date_from, date_to) period
        period_rows = {}
        all_account_ids = set()
        for sl in non_total_slices:
            pkey = (sl["date_from"], sl["date_to"])
            if pkey in period_rows:
                continue
            d_from_rate = date(sl["date_to"].year, 1, 1) if is_balance_sheet else sl["date_from"]
            domain = self._build_base_aml_domain(
                options,
                date_from=None if is_balance_sheet else sl["date_from"],
                date_to=sl["date_to"],
            )
            rows = self._query_aml_rows(
                domain,
                date_from=d_from_rate,
                date_to=sl["date_to"],
                currency_translation=translation,
            )
            period_rows[pkey] = rows
            all_account_ids.update(r["account_id"] for r in rows)

        acc_types, resolve_acc = self._resolve_account_metadata(all_account_ids, consolidate)
        multi_curr_cta = translation == "cta" and len(self.env.companies.currency_id) > 1

        # Compute raw numeric vectors per spec line key
        totals_by_key = {}
        children_by_key = {}
        aml_ids_by_key = {}

        for key, _label, kind, param, sign in spec:
            if kind in ("section", "sub_header"):
                totals_by_key[key] = None
                continue
            if kind in ("accounts", "curr_earnings", "prev_earnings", "cta"):
                vals = []
                child_map = {}  # ckey -> {'code', 'name', 'vals', 'aml_ids'}
                line_aml_ids = []
                for s_idx, sl in enumerate(non_total_slices):
                    rows = period_rows[(sl["date_from"], sl["date_to"])]
                    fy_start = date(sl["date_to"].year, 1, 1)
                    acc_sum = 0.0
                    for r in rows:
                        if not self._row_matches_slice(r, sl):
                            continue
                        atype = acc_types.get(r["account_id"], "")
                        if kind == "accounts" and atype not in param:
                            continue
                        if kind == "curr_earnings" and not (
                            atype in PNL_TYPES and r["date"] >= fy_start
                        ):
                            continue
                        if kind == "prev_earnings" and not (
                            atype == "equity_unaffected"
                            or (atype in PNL_TYPES and r["date"] < fy_start)
                        ):
                            continue
                        if kind == "cta":
                            if not multi_curr_cta or atype not in CTA_ACCOUNT_TYPES:
                                continue
                            # CTA balance is -SUM(cta_value); on BS invert sign (* -1) -> +cta_value
                            contrib = (-r["cta_value"]) * sign
                            acc_sum += contrib
                            continue
                        contrib = r["balance"] * sign
                        acc_sum += contrib
                        line_aml_ids.append(r["id"])
                        if kind == "accounts":
                            ckey, ccode, cname = resolve_acc(r["account_id"], r["company_id"])
                            entry = child_map.setdefault(
                                ckey,
                                {
                                    "code": ccode,
                                    "name": cname,
                                    "vals": [0.0] * len(non_total_slices),
                                    "aml_ids": [],
                                },
                            )
                            entry["vals"][s_idx] += contrib
                            entry["aml_ids"].append(r["id"])
                    vals.append(acc_sum)
                if any(s["is_total"] for s in slices):
                    vals.append(sum(vals))
                totals_by_key[key] = vals
                children_by_key[key] = child_map
                aml_ids_by_key[key] = line_aml_ids
            elif kind in ("subtotal", "total"):
                n_cols = len(slices)
                vals = [0.0] * n_cols
                for ref_key in param:
                    ref_vals = totals_by_key.get(ref_key) or [0.0] * n_cols
                    for i in range(n_cols):
                        vals[i] += ref_vals[i]
                totals_by_key[key] = vals
            elif kind == "band_formula":
                n_cols = len(slices)
                vals = [0.0] * n_cols
                for ref_key, mult in param:
                    ref_vals = totals_by_key.get(ref_key) or [0.0] * n_cols
                    for i in range(n_cols):
                        vals[i] += ref_vals[i] * mult
                totals_by_key[key] = vals

        # Assemble UI line dicts
        out_lines = []
        for key, label, kind, _param, _sign in spec:
            vals = totals_by_key.get(key)
            if kind == "section":
                out_lines.append(
                    {
                        "id": key,
                        "name": label,
                        "row_type": "section",
                        "level": 0,
                        "unfoldable": False,
                        "unfolded": False,
                        "columns": [],
                    }
                )
                continue
            if kind == "sub_header":
                out_lines.append(
                    {
                        "id": key,
                        "name": label,
                        "row_type": "sub_header",
                        "level": 1,
                        "unfoldable": False,
                        "unfolded": False,
                        "columns": [
                            {
                                "value": None,
                                "formatted": "",
                                "is_zero": False,
                                "is_negative": False,
                                "alt": bool(i % 2 == 1),
                            }
                            for i in range(len(slices))
                        ],
                    }
                )
                continue
            all_zero = all(abs(round(v, 2)) < 0.005 for v in (vals or []))
            if (
                hide_zero
                and all_zero
                and kind in ("accounts", "prev_earnings", "curr_earnings", "cta")
            ):
                continue
            child_map = children_by_key.get(key) or {}
            unfoldable = bool(kind == "accounts" and child_map)
            is_unfolded = bool(unfoldable and (unfold_all or key in unfolded_set))
            cells = [self._make_cell(v, currency, rk, i) for i, v in enumerate(vals)]
            row_type = {
                "accounts": "line",
                "curr_earnings": "link_pnl",
                "prev_earnings": "line",
                "cta": "cta",
                "subtotal": "subtotal",
                "total": "total",
                "band_formula": "band_total",
            }.get(kind, "line")
            out_lines.append(
                {
                    "id": key,
                    "name": label,
                    "row_type": row_type,
                    "level": 0
                    if kind == "band_formula"
                    else (1 if kind in ("subtotal", "total") else 2),
                    "unfoldable": unfoldable,
                    "unfolded": is_unfolded,
                    "auditable": bool(aml_ids_by_key.get(key)),
                    "aml_ids": aml_ids_by_key.get(key, [])[:2000],
                    "columns": cells,
                    "raw_values": [round(v, 2) for v in vals],
                }
            )
            if is_unfolded:
                sorted_children = sorted(
                    child_map.items(),
                    key=lambda kv: (kv[1]["code"] == "", kv[1]["code"], kv[1]["name"]),
                )
                child_lines = []
                for ckey, cdata in sorted_children:
                    cvals = list(cdata["vals"])
                    if any(s["is_total"] for s in slices):
                        cvals.append(sum(cvals))
                    if hide_zero and all(abs(round(v, 2)) < 0.005 for v in cvals):
                        continue
                    child_lines.append(
                        {
                            "id": f"{key}__{ckey}",
                            "account_code": cdata["code"],
                            "name": cdata["name"],
                            "row_type": "account_child",
                            "level": 3,
                            "unfoldable": False,
                            "unfolded": False,
                            "auditable": True,
                            "aml_ids": cdata["aml_ids"][:2000],
                            "columns": [
                                self._make_cell(v, currency, rk, i) for i, v in enumerate(cvals)
                            ],
                            "raw_values": [round(v, 2) for v in cvals],
                        }
                    )
                if consolidate:
                    self._inject_account_names_for_consolidation(child_lines)
                out_lines.extend(child_lines)

        headers = [
            {"label": sl["label"], "colspan": 1, "alt": bool(i % 2 == 1)}
            for i, sl in enumerate(slices)
        ]
        subheaders = [{"label": _("Balance"), "alt": bool(i % 2 == 1)} for i in range(len(slices))]
        return headers, subheaders, out_lines

    def _build_trial_balance(self, options):
        currency = self.env.company.currency_id
        rk = options.get("rounding_unit", "decimals")
        translation = options.get("currency_translation", "cta")
        consolidate = bool(options.get("consolidation"))
        hide_zero = bool(options.get("hide_0_lines"))
        search_q = (options.get("filter_search_bar") or "").lower()
        d_from = fields.Date.to_date(options["date"]["date_from"])
        d_to = fields.Date.to_date(options["date"]["date_to"])
        d_rate_from = date(d_to.year, 1, 1)

        init_domain = self._build_base_aml_domain(options, strict_before=d_from)
        per_domain = self._build_base_aml_domain(options, date_from=d_from, date_to=d_to)
        init_rows = self._query_aml_rows(
            init_domain, date_from=d_rate_from, date_to=d_to, currency_translation=translation
        )
        per_rows = self._query_aml_rows(
            per_domain, date_from=d_rate_from, date_to=d_to, currency_translation=translation
        )

        all_acc_ids = {r["account_id"] for r in init_rows} | {r["account_id"] for r in per_rows}
        _acc_types, resolve_acc = self._resolve_account_metadata(all_acc_ids, consolidate)

        buckets = {}
        for r in init_rows:
            ckey, ccode, cname = resolve_acc(r["account_id"], r["company_id"])
            b = buckets.setdefault(
                ckey,
                {
                    "code": ccode,
                    "name": cname,
                    "init": 0.0,
                    "debit": 0.0,
                    "credit": 0.0,
                    "aml_ids": [],
                },
            )
            b["init"] += r["balance"]
            b["aml_ids"].append(r["id"])
        for r in per_rows:
            ckey, ccode, cname = resolve_acc(r["account_id"], r["company_id"])
            b = buckets.setdefault(
                ckey,
                {
                    "code": ccode,
                    "name": cname,
                    "init": 0.0,
                    "debit": 0.0,
                    "credit": 0.0,
                    "aml_ids": [],
                },
            )
            b["debit"] += r["debit"]
            b["credit"] += r["credit"]
            b["aml_ids"].append(r["id"])

        lines = []
        tot_init = tot_deb = tot_cred = tot_end = 0.0
        for ckey, b in sorted(
            buckets.items(), key=lambda kv: (kv[1]["code"] == "", kv[1]["code"], kv[1]["name"])
        ):
            end_bal = b["init"] + b["debit"] - b["credit"]
            if hide_zero and all(
                abs(round(x, 2)) < 0.005 for x in (b["init"], b["debit"], b["credit"], end_bal)
            ):
                continue
            row_dict = {
                "id": f"tb_{ckey}",
                "account_code": b["code"],
                "name": b["name"],
                "row_type": "line",
                "level": 2,
                "unfoldable": False,
                "unfolded": False,
                "auditable": True,
                "aml_ids": b["aml_ids"][:2000],
                "raw_values": [
                    round(b["init"], 2),
                    round(b["debit"], 2),
                    round(b["credit"], 2),
                    round(end_bal, 2),
                ],
                "columns": [
                    self._make_cell(b["init"], currency, rk, 0),
                    self._make_cell(b["debit"], currency, rk, 1),
                    self._make_cell(b["credit"], currency, rk, 1),
                    self._make_cell(end_bal, currency, rk, 2),
                ],
            }
            lines.append(row_dict)
            tot_init += b["init"]
            tot_deb += b["debit"]
            tot_cred += b["credit"]
            tot_end += end_bal

        if consolidate:
            self._inject_account_names_for_consolidation(lines)
        if search_q:
            lines = [ln for ln in lines if search_q in ln["name"].lower()]

        multi_curr_cta = translation == "cta" and len(self.env.companies.currency_id) > 1
        if multi_curr_cta:
            cta_init = self._compute_cumulative_translation_adjustment(
                options,
                {"date_from": str(d_rate_from), "date_to": str(d_to), "strict_before": str(d_from)},
            )
            cta_per = self._compute_cumulative_translation_adjustment(
                options,
                {
                    "date_from": str(d_rate_from),
                    "date_to": str(d_to),
                    "filter_date_from": str(d_from),
                },
            )
            cta_end = cta_init["balance"] + cta_per["debit"] - cta_per["credit"]
            if any(
                abs(round(x, 2)) >= 0.005
                for x in (cta_init["balance"], cta_per["debit"], cta_per["credit"], cta_end)
            ):
                lines.append(
                    {
                        "id": "tb_cta",
                        "name": _("Cumulative Translation Adjustments"),
                        "row_type": "cta",
                        "level": 2,
                        "unfoldable": False,
                        "unfolded": False,
                        "auditable": False,
                        "aml_ids": [],
                        "raw_values": [
                            round(cta_init["balance"], 2),
                            round(cta_per["debit"], 2),
                            round(cta_per["credit"], 2),
                            round(cta_end, 2),
                        ],
                        "columns": [
                            self._make_cell(cta_init["balance"], currency, rk, 0),
                            self._make_cell(cta_per["debit"], currency, rk, 1),
                            self._make_cell(cta_per["credit"], currency, rk, 1),
                            self._make_cell(cta_end, currency, rk, 2),
                        ],
                    }
                )
                tot_init += cta_init["balance"]
                tot_deb += cta_per["debit"]
                tot_cred += cta_per["credit"]
                tot_end += cta_end

        lines.append(
            {
                "id": "tb_total",
                "name": _("Total"),
                "row_type": "total",
                "level": 1,
                "unfoldable": False,
                "unfolded": False,
                "auditable": False,
                "aml_ids": [],
                "raw_values": [
                    round(tot_init, 2),
                    round(tot_deb, 2),
                    round(tot_cred, 2),
                    round(tot_end, 2),
                ],
                "columns": [
                    self._make_cell(tot_init, currency, rk, 0, is_muted_zero=False),
                    self._make_cell(tot_deb, currency, rk, 1, is_muted_zero=False),
                    self._make_cell(tot_cred, currency, rk, 1, is_muted_zero=False),
                    self._make_cell(tot_end, currency, rk, 2, is_muted_zero=False),
                ],
            }
        )
        headers = [
            {"label": _("Initial Balance"), "colspan": 1, "alt": False},
            {"label": options["date"]["string"], "colspan": 2, "alt": True},
            {"label": _("End Balance"), "colspan": 1, "alt": False},
        ]
        subheaders = [
            {"label": _("Balance"), "alt": False},
            {"label": _("Debit"), "alt": True},
            {"label": _("Credit"), "alt": True},
            {"label": _("Balance"), "alt": False},
        ]
        return headers, subheaders, lines

    def _build_general_ledger(self, options):
        currency = self.env.company.currency_id
        rk = options.get("rounding_unit", "decimals")
        translation = options.get("currency_translation", "cta")
        consolidate = bool(options.get("consolidation"))
        unfold_all = bool(options.get("unfold_all"))
        unfolded_set = set(options.get("unfolded_lines") or [])
        hide_zero = bool(options.get("hide_0_lines"))
        search_q = (options.get("filter_search_bar") or "").lower()
        d_to = fields.Date.to_date(options["date"]["date_to"])
        d_rate_from = date(d_to.year, 1, 1)

        domain = self._build_base_aml_domain(options, date_to=d_to)
        rows = self._query_aml_rows(
            domain, date_from=d_rate_from, date_to=d_to, currency_translation=translation
        )
        _acc_types, resolve_acc = self._resolve_account_metadata(
            {r["account_id"] for r in rows}, consolidate
        )

        partner_ids = {r["partner_id"] for r in rows if r["partner_id"]}
        partners = {
            p.id: p.name for p in self.env["res.partner"].sudo().browse(sorted(partner_ids))
        }
        curr_ids = {r["currency_id"] for r in rows if r["currency_id"]}
        currencies = {
            c.id: c.name for c in self.env["res.currency"].sudo().browse(sorted(curr_ids))
        }
        move_ids = {r["move_id"] for r in rows if r["move_id"]}
        moves = {m.id: m.name for m in self.env["account.move"].sudo().browse(sorted(move_ids))}

        buckets = {}
        for r in rows:
            ckey, ccode, cname = resolve_acc(r["account_id"], r["company_id"])
            b = buckets.setdefault(
                ckey,
                {
                    "code": ccode,
                    "name": cname,
                    "debit": 0.0,
                    "credit": 0.0,
                    "balance": 0.0,
                    "items": [],
                },
            )
            b["debit"] += r["debit"]
            b["credit"] += r["credit"]
            b["balance"] += r["balance"]
            b["items"].append(r)

        def _text_cell(txt, alt=False):
            return {
                "value": None,
                "formatted": txt or "",
                "is_text": True,
                "is_zero": False,
                "is_negative": False,
                "alt": alt,
            }

        lines = []
        tot_deb = tot_cred = tot_bal = 0.0
        for ckey, b in sorted(
            buckets.items(), key=lambda kv: (kv[1]["code"] == "", kv[1]["code"], kv[1]["name"])
        ):
            if hide_zero and all(
                abs(round(x, 2)) < 0.005 for x in (b["debit"], b["credit"], b["balance"])
            ):
                continue
            lid = f"gl_{ckey}"
            parent_line = {
                "id": lid,
                "account_code": b["code"],
                "name": b["name"],
                "row_type": "line",
                "level": 2,
                "unfoldable": True,
                "unfolded": bool(unfold_all or lid in unfolded_set),
                "auditable": True,
                "aml_ids": [it["id"] for it in b["items"]][:2000],
                "raw_values": [round(b["debit"], 2), round(b["credit"], 2), round(b["balance"], 2)],
                "columns": [
                    _text_cell("", False),
                    _text_cell("", True),
                    _text_cell("", False),
                    self._make_cell(b["debit"], currency, rk, 1),
                    self._make_cell(b["credit"], currency, rk, 0),
                    self._make_cell(b["balance"], currency, rk, 1),
                ],
            }
            if consolidate:
                self._inject_account_names_for_consolidation([parent_line])
            if search_q and search_q not in parent_line["name"].lower():
                continue
            lines.append(parent_line)
            tot_deb += b["debit"]
            tot_cred += b["credit"]
            tot_bal += b["balance"]
            if parent_line["unfolded"]:
                running = 0.0
                for it in sorted(b["items"], key=lambda x: (x["date"], x["id"]))[:200]:
                    running += it["balance"]
                    m_name = moves.get(it["move_id"], "")
                    c_lbl = f"{m_name} {it['label']}".strip()
                    orig_curr = currencies.get(it["currency_id"], "")
                    curr_txt = (
                        f"{it['amount_currency']:,.2f} {orig_curr}"
                        if orig_curr and orig_curr != currency.name
                        else ""
                    )
                    lines.append(
                        {
                            "id": f"gl_aml_{it['id']}",
                            "name": c_lbl,
                            "row_type": "account_child",
                            "level": 3,
                            "unfoldable": False,
                            "unfolded": False,
                            "auditable": True,
                            "aml_ids": [it["id"]],
                            "columns": [
                                _text_cell(
                                    it["date"].strftime("%m/%d/%Y") if it["date"] else "", False
                                ),
                                _text_cell(partners.get(it["partner_id"], ""), True),
                                _text_cell(curr_txt, False),
                                self._make_cell(it["debit"], currency, rk, 1),
                                self._make_cell(it["credit"], currency, rk, 0),
                                self._make_cell(running, currency, rk, 1),
                            ],
                        }
                    )

        multi_curr_cta = translation == "cta" and len(self.env.companies.currency_id) > 1
        if multi_curr_cta:
            cta = self._compute_cumulative_translation_adjustment(
                options, {"date_from": str(d_rate_from), "date_to": str(d_to)}
            )
            if abs(round(cta["balance"], 2)) >= 0.005:
                lines.append(
                    {
                        "id": "gl_cta",
                        "name": _("Cumulative Translation Adjustments"),
                        "row_type": "cta",
                        "level": 2,
                        "unfoldable": False,
                        "unfolded": False,
                        "auditable": False,
                        "aml_ids": [],
                        "raw_values": [
                            round(cta["debit"], 2),
                            round(cta["credit"], 2),
                            round(cta["balance"], 2),
                        ],
                        "columns": [
                            _text_cell("", False),
                            _text_cell("", True),
                            _text_cell("", False),
                            self._make_cell(cta["debit"], currency, rk, 1),
                            self._make_cell(cta["credit"], currency, rk, 0),
                            self._make_cell(cta["balance"], currency, rk, 1),
                        ],
                    }
                )
                tot_deb += cta["debit"]
                tot_cred += cta["credit"]
                tot_bal += cta["balance"]

        lines.append(
            {
                "id": "gl_total",
                "name": _("Total General Ledger"),
                "row_type": "total",
                "level": 1,
                "unfoldable": False,
                "unfolded": False,
                "auditable": False,
                "aml_ids": [],
                "raw_values": [round(tot_deb, 2), round(tot_cred, 2), round(tot_bal, 2)],
                "columns": [
                    _text_cell("", False),
                    _text_cell("", True),
                    _text_cell("", False),
                    self._make_cell(tot_deb, currency, rk, 1, is_muted_zero=False),
                    self._make_cell(tot_cred, currency, rk, 0, is_muted_zero=False),
                    self._make_cell(tot_bal, currency, rk, 1, is_muted_zero=False),
                ],
            }
        )
        headers = []
        subheaders = [
            {"label": _("Date"), "alt": False, "align": "left"},
            {"label": _("Partner"), "alt": True, "align": "left"},
            {"label": _("Currency"), "alt": False, "align": "right"},
            {"label": _("Debit"), "alt": True, "align": "right"},
            {"label": _("Credit"), "alt": False, "align": "right"},
            {"label": _("Balance"), "alt": True, "align": "right"},
        ]
        return headers, subheaders, lines

    @api.model
    def resolve_consolidation_report_id(self, report_id=False, report_xmlid=False):
        if report_id:
            rec = self.browse(int(report_id)).exists()
            if rec:
                return rec.id
        if report_xmlid:
            rec = self.env.ref(report_xmlid, raise_if_not_found=False)
            if rec:
                return rec.id
        fallback = self.env.ref(
            "complete_consolidation.report_balance_sheet", raise_if_not_found=False
        )
        return fallback.id if fallback else self.search([], limit=1).id

    def get_report_information(self, options=None):
        """Main RPC payload powering the OWL account_report client action."""
        self.ensure_one()
        if not self.consolidation_report_kind:
            return super().get_report_information(options)
        resolved_options = self.get_options(options)
        kind = resolved_options["report_kind"]
        if kind == "balance_sheet":
            headers, subheaders, lines = self._build_statement_lines(
                resolved_options, BALANCE_SHEET_SPEC, is_balance_sheet=True
            )
        elif kind == "profit_and_loss":
            headers, subheaders, lines = self._build_statement_lines(
                resolved_options, PNL_SPEC, is_balance_sheet=False
            )
        elif kind == "trial_balance":
            headers, subheaders, lines = self._build_trial_balance(resolved_options)
        else:
            headers, subheaders, lines = self._build_general_ledger(resolved_options)

        warnings = []
        if (
            resolved_options.get("multi_currency_consolidation")
            and resolved_options.get("currency_translation") == "cta"
            and not resolved_options.get("dismissed_cta_warning")
        ):
            warnings.append(
                {
                    "id": "cta_notice",
                    "level": "info",
                    "message": _(
                        "Multi-currency CTA translation is active (historical rates for equity, "
                        "period average rates for income/expenses, closing rate for "
                        "assets/liabilities). Translation differences appear on the "
                        "Cumulative Translation Adjustments line."
                    ),
                }
            )
        pnl_report = self.env.ref(
            "complete_consolidation.report_profit_and_loss", raise_if_not_found=False
        )
        return {
            "options": resolved_options,
            "column_headers": headers,
            "column_subheaders": subheaders,
            "lines": lines,
            "warnings": warnings,
            "pnl_report_id": pnl_report.id if pnl_report else False,
        }

    def action_audit_move_lines(self, aml_ids, options=None, line_name=None):
        """Return multi-company audit list action with consolidated Balance & 12-decimal Rate."""
        self.ensure_one()
        opts = options or self.get_options()
        d_to = opts.get("date", {}).get("date_to") or str(fields.Date.context_today(self))
        d_from = opts.get("date", {}).get("date_from") or str(
            date(fields.Date.to_date(d_to).year, 1, 1)
        )
        view = self.env.ref(
            "complete_consolidation.view_move_line_consolidation_audit_tree",
            raise_if_not_found=False,
        )
        return {
            "name": line_name or _("Consolidated Journal Items"),
            "type": "ir.actions.act_window",
            "res_model": "account.move.line",
            "view_mode": "list,form",
            "views": [(view.id if view else False, "list"), (False, "form")],
            "domain": [("id", "in", aml_ids or [])],
            "context": {
                "create": False,
                "allowed_company_ids": self.env.companies.ids,
                "currency_translation": opts.get("currency_translation", "cta"),
                "date_from": d_from,
                "date_to": d_to,
            },
        }
