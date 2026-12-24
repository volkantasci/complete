# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date, timedelta

from odoo import Command, fields, models
from odoo.exceptions import UserError

from .account_report_engine import encode_line_id


class TaxReportBaseHandler(models.AbstractModel):
    _name = "account.tax.report.handler"
    _inherit = ["account.report.custom.handler"]
    _description = "Tax Report Base Handler"
    _handles_growth_internally = True

    def _custom_options_initializer(self, report, options: dict, previous_options=None) -> None:
        options["highlight_negative"] = True
        if not any(
            b.get("action") == "action_open_tax_returns_shortcut"
            for b in options.get("cog_buttons") or []
        ):
            options.setdefault("cog_buttons", []).append(
                {
                    "name": self.env._("Tax Returns"),
                    "sequence": 50,
                    "action": "action_open_tax_returns_shortcut",
                }
            )

    def action_open_tax_returns_shortcut(self, report, options: dict, action_param=None) -> dict:
        return self.env["account.return"].action_open_tax_return_view()

    def _customize_warnings(self, report, options: dict, warnings: list[dict]) -> None:
        cg = options["column_groups"][0]
        dom = report._base_aml_domain(options, cg, "strict_range")
        archived_tags = (
            self.env["account.account.tag"]
            .with_context(active_test=False)
            .search([("active", "=", False), ("applicability", "=", "taxes")])
        )
        if not archived_tags:
            return
        affected = self.env["account.move.line"].search(
            [*dom, ("tax_tag_ids", "in", archived_tags.ids)]
        )
        if affected:
            warnings.append(
                {
                    "id": "archived_tax_tags",
                    "level": "warning",
                    "message": self.env._(
                        "%s journal item(s) in this period reference archived tax tags "
                        "and may be excluded from tax grids.",
                        len(affected),
                    ),
                    "action_text": self.env._("Audit items"),
                    "action": {
                        "type": "ir.actions.act_window",
                        "name": self.env._("Items with Archived Tax Tags"),
                        "res_model": "account.move.line",
                        "view_mode": "list,form",
                        "views": [(False, "list"), (False, "form")],
                        "domain": [("id", "in", affected.ids)],
                    },
                }
            )
        if self.env["account.return"].has_access("read"):
            returns = self.env["account.return"].search(
                [("company_id", "in", options.get("company_ids") or self.env.companies.ids)]
            )
            for ret in returns.filtered(lambda r: r.return_type_category == "account_return"):
                warnings.append(
                    {
                        "id": f"return_pending_{ret.id}",
                        "level": "warning",
                        "message": self.env._("Tax return '%s' is pending.", ret.name),
                    }
                )


class GenericTaxReportHandler(models.AbstractModel):
    _name = "account.generic.tax.report.handler"
    _inherit = ["account.tax.report.handler"]
    _description = "Generic Tax Report Handler (Grouped by Tax)"
    _grouping_mode = "tax"

    def _collect_tax_groups(self, report, options: dict) -> list[dict]:
        cgs = [cg for cg in options["column_groups"] if not cg.get("is_budget")]
        cols = options["columns"]
        buckets: dict[tuple, dict] = {}
        for cg in cgs:
            dom = report._base_aml_domain(options, cg, "strict_range")
            amls = self.env["account.move.line"].search(dom)
            gkey = cg["key"]
            for ln in amls:
                for tax in ln.tax_ids:
                    section = (
                        self.env._("Sales")
                        if tax.type_tax_use == "sale"
                        else self.env._("Purchases")
                    )
                    key = (
                        section,
                        tax.id,
                        tax.name,
                        ln.account_id.id,
                        f"{ln.account_id.code} {ln.account_id.name}".strip(),
                    )
                    slot = buckets.setdefault(key, {"net": {}, "tax": {}, "ids": []})
                    sign = -1.0 if tax.type_tax_use == "sale" else 1.0
                    slot["net"][gkey] = slot["net"].get(gkey, 0.0) + sign * ln.balance
                    slot["ids"].append(ln.id)
                if ln.tax_line_id:
                    tax = ln.tax_line_id
                    section = (
                        self.env._("Sales")
                        if tax.type_tax_use == "sale"
                        else self.env._("Purchases")
                    )
                    key = (
                        section,
                        tax.id,
                        tax.name,
                        ln.account_id.id,
                        f"{ln.account_id.code} {ln.account_id.name}".strip(),
                    )
                    slot = buckets.setdefault(key, {"net": {}, "tax": {}, "ids": []})
                    sign = -1.0 if tax.type_tax_use == "sale" else 1.0
                    slot["tax"][gkey] = slot["tax"].get(gkey, 0.0) + sign * ln.balance
                    slot["ids"].append(ln.id)
        if not buckets:
            return []
        lines = []
        for section in (self.env._("Sales"), self.env._("Purchases")):
            sec_items = [(k, v) for k, v in buckets.items() if k[0] == section]
            if not sec_items:
                continue
            lines.append(
                {
                    "id": encode_line_id([(f"tax_sec_{section}", None, None)]),
                    "name": section,
                    "level": 0,
                    "is_section_bar": True,
                    "spacer_before": bool(lines),
                    "columns": [
                        {"name": "", "no_format": None, "is_zero": True, "shaded": c.get("shaded")}
                        for c in cols
                    ],
                }
            )
            sec_net, sec_tax = {}, {}
            if self._grouping_mode == "tax":
                grouped = {}
                for (_s, tid, tname, _aid, _albl), data in sec_items:
                    g = grouped.setdefault((tid, tname), {"net": {}, "tax": {}, "ids": []})
                    for gk, val in data["net"].items():
                        g["net"][gk] = g["net"].get(gk, 0.0) + val
                    for gk, val in data["tax"].items():
                        g["tax"][gk] = g["tax"].get(gk, 0.0) + val
                    g["ids"].extend(data["ids"])
                for (tid, tname), data in sorted(grouped.items(), key=lambda kv: kv[0][1]):
                    cells = []
                    for col in cols:
                        gk = col["column_group_key"]
                        val = (
                            data["net"].get(gk, 0.0)
                            if col["expression_label"] == "net"
                            else data["tax"].get(gk, 0.0)
                        )
                        if col["expression_label"] == "net":
                            sec_net[gk] = sec_net.get(gk, 0.0) + val
                        else:
                            sec_tax[gk] = sec_tax.get(gk, 0.0) + val
                        cells.append(
                            report._make_cell(
                                val,
                                col,
                                options,
                                extra={
                                    "auditable": True,
                                    "domain": [("id", "in", data["ids"])],
                                    "name": tname,
                                },
                            )
                        )
                    lines.append(
                        {
                            "id": encode_line_id([(section, "account.tax", tid)]),
                            "name": tname,
                            "level": 1,
                            "columns": cells,
                        }
                    )
            else:
                outer_idx = (3, 4) if self._grouping_mode == "account_tax" else (1, 2)
                inner_idx = (1, 2) if self._grouping_mode == "account_tax" else (3, 4)
                tree: dict[tuple, dict[tuple, dict]] = {}
                for key, data in sec_items:
                    ok = (key[outer_idx[0]], key[outer_idx[1]])
                    ik = (key[inner_idx[0]], key[inner_idx[1]])
                    slot = tree.setdefault(ok, {}).setdefault(ik, {"net": {}, "tax": {}, "ids": []})
                    for gk, val in data["net"].items():
                        slot["net"][gk] = slot["net"].get(gk, 0.0) + val
                    for gk, val in data["tax"].items():
                        slot["tax"][gk] = slot["tax"].get(gk, 0.0) + val
                    slot["ids"].extend(data["ids"])
                for (oid, olbl), children in sorted(tree.items(), key=lambda kv: kv[0][1]):
                    onet, otax = {}, {}
                    child_rows = []
                    for (iid, ilbl), data in sorted(children.items(), key=lambda kv: kv[0][1]):
                        ccells = []
                        for col in cols:
                            gk = col["column_group_key"]
                            val = (
                                data["net"].get(gk, 0.0)
                                if col["expression_label"] == "net"
                                else data["tax"].get(gk, 0.0)
                            )
                            target = onet if col["expression_label"] == "net" else otax
                            target[gk] = target.get(gk, 0.0) + val
                            sec_target = sec_net if col["expression_label"] == "net" else sec_tax
                            sec_target[gk] = sec_target.get(gk, 0.0) + val
                            ccells.append(
                                report._make_cell(
                                    val,
                                    col,
                                    options,
                                    extra={
                                        "auditable": True,
                                        "domain": [("id", "in", data["ids"])],
                                        "name": ilbl,
                                    },
                                )
                            )
                        child_rows.append(
                            {
                                "id": encode_line_id([(f"{section}_{oid}", None, iid)]),
                                "name": ilbl,
                                "level": 2,
                                "columns": ccells,
                            }
                        )
                    ocells = [
                        report._make_cell(
                            onet.get(c["column_group_key"], 0.0)
                            if c["expression_label"] == "net"
                            else otax.get(c["column_group_key"], 0.0),
                            c,
                            options,
                        )
                        for c in cols
                    ]
                    lines.append(
                        {
                            "id": encode_line_id([(f"{section}_grp", None, oid)]),
                            "name": olbl,
                            "level": 1,
                            "unfolded": True,
                            "columns": ocells,
                        }
                    )
                    lines.extend(child_rows)
            tcells = [
                report._make_cell(
                    sec_net.get(c["column_group_key"], 0.0)
                    if c["expression_label"] == "net"
                    else sec_tax.get(c["column_group_key"], 0.0),
                    c,
                    options,
                )
                for c in cols
            ]
            lines.append(
                {
                    "id": encode_line_id([(f"tax_tot_{section}", None, None)]),
                    "name": self.env._("Total %s", section),
                    "level": 1,
                    "is_total": True,
                    "columns": tcells,
                }
            )
        return lines

    def _dynamic_lines_generator(self, report, options: dict) -> list[dict]:
        return self._collect_tax_groups(report, options)


class GenericTaxAccountTaxHandler(models.AbstractModel):
    _name = "account.generic.tax.report.handler.account.tax"
    _inherit = ["account.generic.tax.report.handler"]
    _description = "Generic Tax Report Handler (Account > Tax)"
    _grouping_mode = "account_tax"


class GenericTaxTaxAccountHandler(models.AbstractModel):
    _name = "account.generic.tax.report.handler.tax.account"
    _inherit = ["account.generic.tax.report.handler"]
    _description = "Generic Tax Report Handler (Tax > Account)"
    _grouping_mode = "tax_account"


class MulticurrencyRevaluationHandler(models.AbstractModel):
    _name = "account.multicurrency.revaluation.report.handler"
    _inherit = ["account.report.custom.handler"]
    _description = "Unrealized Currency Gains and Losses Handler"
    _handles_growth_internally = True

    def _custom_options_initializer(self, report, options: dict, previous_options=None) -> None:
        prev = previous_options or {}
        comp = self.env["res.company"].browse(options["main_company_id"])
        as_of = fields.Date.to_date(options["date"]["date_to"])
        rate_date = as_of + timedelta(days=1)
        foreign = self.env["res.currency"].search(
            [("active", "=", True), ("id", "!=", comp.currency_id.id)]
        )
        prev_rates = prev.get("currency_rates") or {}
        rates = {}
        for cur in foreign:
            key = str(cur.id)
            if key in prev_rates and float(prev_rates[key].get("rate") or 0) > 0:
                rate_val = float(prev_rates[key]["rate"])
            else:
                rate_val = comp.currency_id._get_conversion_rate(
                    comp.currency_id, cur, comp, rate_date
                )
            rates[key] = {
                "currency_id": cur.id,
                "currency_name": cur.name,
                "display_name": (
                    f"{cur.name} (1 {comp.currency_id.name} = {rate_val:.4f} {cur.name})"
                ),
                "rate": rate_val,
            }
        options["currency_rates"] = rates
        options["load_more_limit"] = (
            5000 if prev.get("revaluation_adjustment_mode") else 80
        )
        options["revaluation_adjustment_mode"] = bool(
            prev.get("revaluation_adjustment_mode", False)
        )
        options["highlight_negative"] = True
        options["column_headers"] = []
        options["columns"] = [
            {
                "name": self.env._("Balance in Foreign Currency"),
                "expression_label": "bal_curr",
                "figure_type": "string",
                "shaded": False,
            },
            {
                "name": self.env._("Balance at Operation Rate"),
                "expression_label": "bal_op",
                "figure_type": "monetary",
                "shaded": True,
            },
            {
                "name": self.env._("Balance at Current Rate"),
                "expression_label": "bal_now",
                "figure_type": "monetary",
                "shaded": False,
            },
            {
                "name": self.env._("Adjustment"),
                "expression_label": "adjustment",
                "figure_type": "monetary",
                "shaded": True,
            },
        ]
        options["buttons"].append(
            {
                "name": self.env._("Adjustment Entry"),
                "sequence": 20,
                "action": "action_open_revaluation_wizard",
                "primary": False,
            }
        )

    def _compute_revaluation_data(self, report, options: dict) -> tuple[list[dict], list[dict]]:
        comp = self.env["res.company"].browse(options["main_company_id"])
        cg = options["column_groups"][0]
        dom = [
            ("currency_id", "!=", comp.currency_id.id),
            ("currency_id", "!=", False),
            (
                "account_id.account_type",
                "in",
                ("asset_receivable", "liability_payable", "asset_cash"),
            ),
        ]
        _t, _c, rows = report._fetch_aml_totals(dom, options, cg, "from_beginning")
        grouped: dict[tuple[int, int], dict] = {}
        for r in rows:
            is_open = r["account_type"] in ("asset_receivable", "liability_payable")
            amt_cur = r["amount_residual_currency"] if is_open else r["amount_currency"]
            amt_op = r["amount_residual"] if is_open else r["balance"]
            if abs(amt_cur) < 1e-6 and abs(amt_op) < 1e-6:
                continue
            slot = grouped.setdefault(
                (r["currency_id"], r["account_id"]), {"amt_cur": 0.0, "amt_op": 0.0, "ids": []}
            )
            slot["amt_cur"] += amt_cur
            slot["amt_op"] += amt_op
            slot["ids"].append(r["id"])
        rates = options.get("currency_rates") or {}
        included, excluded = [], []
        for (cid, aid), data in sorted(grouped.items()):
            cur = self.env["res.currency"].browse(cid)
            acc = self.env["account.account"].browse(aid)
            rate = float((rates.get(str(cid)) or {}).get("rate") or 1.0)
            bal_now = data["amt_cur"] / rate if abs(rate) > 1e-12 else data["amt_op"]
            adj = bal_now - data["amt_op"]
            if comp.currency_id.is_zero(data["amt_cur"]) and comp.currency_id.is_zero(adj):
                continue
            entry = {
                "currency_id": cid,
                "currency_name": cur.name,
                "currency_symbol": cur.symbol,
                "rate_label": (rates.get(str(cid)) or {}).get("display_name") or cur.name,
                "account_id": aid,
                "account_label": f"{acc.code} {acc.name}".strip(),
                "amt_cur": data["amt_cur"],
                "amt_op": data["amt_op"],
                "bal_now": bal_now,
                "adjustment": adj,
                "ids": data["ids"],
            }
            if cur in acc.exclude_provision_currency_ids:
                excluded.append(entry)
            else:
                included.append(entry)
        return included, excluded

    def _dynamic_lines_generator(self, report, options: dict) -> list[dict]:
        cols = options["columns"]
        included, excluded = self._compute_revaluation_data(report, options)
        lines = []
        adjustment_mode = bool(options.get("revaluation_adjustment_mode"))
        for sec_code, sec_title, items, is_excl in (
            ("to_adjust", self.env._("Accounts To Adjust"), included, False),
            ("excluded", self.env._("Excluded Accounts"), excluded, True),
        ):
            if not items and is_excl:
                continue
            lines.append(
                {
                    "id": encode_line_id([(f"rev_{sec_code}", None, None)]),
                    "name": sec_title,
                    "level": 0,
                    "is_section_bar": True,
                    "spacer_before": bool(lines),
                    "columns": [
                        {"name": "", "no_format": None, "is_zero": True, "shaded": c.get("shaded")}
                        for c in cols
                    ],
                }
            )
            by_cur: dict[str, list[dict]] = {}
            for it in items:
                by_cur.setdefault(it["rate_label"], []).append(it)
            for rate_lbl, c_items in by_cur.items():
                lines.append(
                    {
                        "id": encode_line_id(
                            [(f"rev_cur_{sec_code}", None, c_items[0]["currency_id"])]
                        ),
                        "name": rate_lbl,
                        "level": 1,
                        "unfolded": True,
                        "columns": [
                            report._make_cell("", cols[0], options),
                            report._make_cell(sum(x["amt_op"] for x in c_items), cols[1], options),
                            report._make_cell(sum(x["bal_now"] for x in c_items), cols[2], options),
                            report._make_cell(
                                sum(x["adjustment"] for x in c_items), cols[3], options
                            ),
                        ],
                    }
                )
                for it in c_items:
                    toggle_lbl = self.env._("Include") if is_excl else self.env._("Exclude")
                    if adjustment_mode:
                        continue
                    lines.append(
                        {
                            "id": encode_line_id(
                                [
                                    (f"rev_{sec_code}", "res.currency", it["currency_id"]),
                                    (None, "account.account", it["account_id"]),
                                ]
                            ),
                            "name": it["account_label"],
                            "level": 2,
                            "model": "account.account",
                            "res_id": it["account_id"],
                            "caret_options": [
                                {
                                    "label": toggle_lbl,
                                    "action": "action_toggle_provision_exclusion",
                                    "account_id": it["account_id"],
                                    "currency_id": it["currency_id"],
                                }
                            ],
                            "columns": [
                                report._make_cell(
                                    f"{it['amt_cur']:,.2f} {it['currency_name']}", cols[0], options
                                ),
                                report._make_cell(
                                    it["amt_op"],
                                    cols[1],
                                    options,
                                    extra={"auditable": True, "domain": [("id", "in", it["ids"])]},
                                ),
                                report._make_cell(it["bal_now"], cols[2], options),
                                report._make_cell(it["adjustment"], cols[3], options),
                            ],
                        }
                    )
        return lines

    def action_toggle_provision_exclusion(self, report, options: dict, params: dict) -> dict:
        acc = self.env["account.account"].browse(int(params["account_id"]))
        cid = int(params["currency_id"])
        if cid in acc.exclude_provision_currency_ids.ids:
            acc.exclude_provision_currency_ids = [Command.unlink(cid)]
        else:
            acc.exclude_provision_currency_ids = [Command.link(cid)]
        return {"type": "reload_report"}

    def action_open_revaluation_wizard(self, report, options: dict, action_param=None) -> dict:
        comp = self.env["res.company"].browse(options["main_company_id"])
        wizard_report = self.env["account.report"].search(
            [("custom_handler_model_id.model", "=", self._name)], limit=1
        ) or report
        preview_opts = wizard_report.get_options(
            {
                **{k: v for k, v in options.items() if k != "column_groups"},
                "export_mode": "file",
                "revaluation_adjustment_mode": True,
                "unfold_all": True,
                "selected_horizontal_group_id": False,
                "selected_budget_ids": [],
                "selected_journal_ids": [],
                "selected_journal_group_id": False,
                "selected_ir_filter_ids": [],
                "analytic_accounts": [],
                "analytic_plans": [],
                "analytic_accounts_groupby": [],
                "analytic_plans_groupby": [],
                "tax_unit": False,
                "tax_unit_id": False,
                "line_comparison_id": False,
                "comparison": {
                    "filter": "no_comparison",
                    "period_order": "descending",
                    "display_mode": "percentage",
                    "number_period": 1,
                },
            }
        )
        included, _excl = self._compute_revaluation_data(wizard_report, preview_opts)
        as_of = fields.Date.to_date(options["date"]["date_to"])
        journal = comp.account_revaluation_journal_id or self.env["account.journal"].search(
            [("company_id", "=", comp.id), ("type", "=", "general")],
            order="sequence asc, id asc",
            limit=1,
        )
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Foreign Currency Revaluation Entry"),
            "res_model": "account.multicurrency.revaluation.wizard",
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "new",
            "context": {
                "default_company_id": comp.id,
                "default_date": str(as_of),
                "default_reversal_date": str(as_of + timedelta(days=1)),
                "default_journal_id": journal.id or False,
                "default_expense_provision_account_id": (
                    comp.account_revaluation_expense_provision_account_id.id or False
                ),
                "default_income_provision_account_id": (
                    comp.account_revaluation_income_provision_account_id.id or False
                ),
                "default_preview_data": included,
            },
        }


class DeferredReportBaseHandler(models.AbstractModel):
    _name = "account.deferred.report.handler"
    _inherit = ["account.report.custom.handler"]
    _description = "Deferred Schedule Base Report Handler"
    _handles_growth_internally = True
    _deferred_kind = "revenue"

    def _custom_options_initializer(self, report, options: dict, previous_options=None) -> None:
        prev = previous_options or {}
        options["search_bar"] = True
        options["highlight_negative"] = True
        gb = (
            prev.get("deferred_grouping")
            if prev.get("deferred_grouping") in ("account", "entry")
            else "account"
        )
        options["deferred_grouping"] = gb
        options["show_generated_deferrals"] = bool(prev.get("show_generated_deferrals", False))
        options["column_headers"] = []
        options["columns"] = [
            {
                "name": self.env._("Total"),
                "expression_label": "total",
                "figure_type": "monetary",
                "shaded": False,
            },
            {
                "name": self.env._("Not Started"),
                "expression_label": "not_started",
                "figure_type": "monetary",
                "shaded": True,
            },
            {
                "name": self.env._("Before"),
                "expression_label": "before",
                "figure_type": "monetary",
                "shaded": False,
            },
            {
                "name": options["date"]["string"],
                "expression_label": "current",
                "figure_type": "monetary",
                "shaded": True,
            },
            {
                "name": self.env._("Recognized"),
                "expression_label": "recognized",
                "figure_type": "monetary",
                "shaded": False,
            },
            {
                "name": self.env._("≤ 12 Months"),
                "expression_label": "within_12m",
                "figure_type": "monetary",
                "shaded": True,
            },
            {
                "name": self.env._("> 12 Months"),
                "expression_label": "after_12m",
                "figure_type": "monetary",
                "shaded": False,
            },
        ]
        options["buttons"].append(
            {
                "name": self.env._("Generate entry"),
                "sequence": 20,
                "action": "action_generate_deferral_entry",
                "primary": False,
            }
        )
        options["show_deferred_account_warning"] = True


    def _prorate_buckets(self, total: float, s_dt, e_dt, p_from, p_to) -> dict[str, float]:
        span = max(1, (e_dt - s_dt).days + 1)

        def _overlap(a_start, a_end):
            lo = max(s_dt, a_start)
            hi = min(e_dt, a_end)
            return max(0, (hi - lo).days + 1) if hi >= lo else 0

        if s_dt > p_to:
            not_started = total
            before = current = recognized = 0.0
        else:
            not_started = 0.0
            before_days = _overlap(s_dt, p_from - timedelta(days=1)) if s_dt < p_from else 0
            cur_days = _overlap(p_from, p_to)
            before = total * (before_days / span)
            current = total * (cur_days / span)
            recognized = before + current
        after_start = max(s_dt, p_to + timedelta(days=1))
        m12_end = p_to + timedelta(days=365)
        w12_days = _overlap(after_start, m12_end) if e_dt >= after_start else 0
        rem = total - recognized
        within_12m = (
            min(rem, total * (w12_days / span)) if rem >= 0 else max(rem, total * (w12_days / span))
        )
        after_12m = rem - within_12m
        return {
            "total": total,
            "not_started": not_started,
            "before": before,
            "current": current,
            "recognized": recognized,
            "within_12m": within_12m,
            "after_12m": after_12m,
        }

    def _cached_deferred_source_rows(self, options: dict):
        """Return every deferred source line for the selected companies (unfiltered)."""
        acc_types = (
            ("income", "income_other")
            if self._deferred_kind == "revenue"
            else ("expense", "expense_direct_cost", "expense_depreciation")
        )
        dom = [
            ("company_id", "in", options["company_ids"]),
            ("parent_state", "=", "posted"),
            ("deferred_start_date", "!=", False),
            ("deferred_end_date", "!=", False),
            ("account_id.account_type", "in", acc_types),
        ]
        cache_key = (
            "deferred_lines",
            self._deferred_kind,
            tuple(options["company_ids"]),
        )
        cached = self.env.cr.cache.get(cache_key)
        if cached is None:
            cached = list(self.env["account.move.line"].search(dom).ids)
            self.env.cr.cache[cache_key] = cached
        return self.env["account.move.line"].browse(cached)

    def _deferred_line_in_period(self, ln, p_from, p_to) -> bool:
        """A deferred line belongs to a period when its own date (or its statement line
        date) falls inside the period and its schedule is valid."""
        if not ln.deferred_start_date or not ln.deferred_end_date:
            return False
        if ln.deferred_end_date < ln.deferred_start_date:
            return False
        line_date = ln.date
        if ln.statement_line_id and ln.statement_line_id.date:
            line_date = ln.statement_line_id.date
        if line_date and (line_date < p_from or line_date > p_to):
            return False
        return True

    def _query_deferred_lines(self, report, options: dict) -> list[dict]:
        cg = options["column_groups"][0]
        p_from = fields.Date.to_date(cg["date"]["date_from"])
        p_to = fields.Date.to_date(cg["date"]["date_to"])
        amls = self._cached_deferred_source_rows(options)
        sign = -1.0 if self._deferred_kind == "revenue" else 1.0
        entries = []
        for ln in amls:
            if not self._deferred_line_in_period(ln, p_from, p_to):
                continue
            deductible_balance = ln._get_deferral_deductible_balance()
            b = self._prorate_buckets(
                deductible_balance * sign,
                ln.deferred_start_date,
                ln.deferred_end_date,
                p_from,
                p_to,
            )
            entries.append(
                {
                    "aml": ln,
                    "account_id": ln.account_id.id,
                    "account_label": f"{ln.account_id.code} {ln.account_id.name}".strip(),
                    "label": f"{ln.move_id.name} — {ln.name}",
                    "buckets": b,
                }
            )
        return entries

    def _is_generated_deferral(self, aml, p_to) -> bool:
        today = fields.Date.context_today(self)
        return bool(
            aml.deferral_move_ids.filtered(
                lambda m: (
                    m.state == "posted" and (m.date or today) <= p_to
                )
                or (
                    m.state == "draft"
                    and m.auto_post in ("at_date", "monthly", "quarterly", "yearly")
                    and (not m.date or m.date <= p_to)
                )
            )
        )

    def _split_generated_deferrals(self, items, p_to):
        kept, generated = [], []
        for it in items:
            if self._is_generated_deferral(it["aml"], p_to):
                generated.append(it)
            else:
                kept.append(it)
        return kept, generated

    def _get_lines(self, report, options: dict) -> list[dict]:
        items = self._query_deferred_lines(report, options)
        if options.get("show_generated_deferrals"):
            return items
        p_to = fields.Date.to_date(options["column_groups"][0]["date"]["date_to"])
        kept, _generated = self._split_generated_deferrals(items, p_to)
        return kept

    def _get_deferred_accounts(self, report, options: dict):
        comp = self.env["res.company"].browse(options["main_company_id"])
        if self._deferred_kind == "expense":
            acc = comp.deferred_expense_account_id
            if acc:
                return acc
            return self.env["account.account"].search(
                [("company_ids", "in", [comp.id]), ("account_type", "=", "asset_prepayments")],
                limit=1,
            )
        acc = comp.deferred_revenue_account_id
        if acc:
            return acc
        return self.env["account.account"].search(
            [("company_ids", "in", [comp.id]), ("code", "=", "2120")], limit=1
        )

    def _customize_warnings(self, report, options: dict, warnings: list[dict]) -> None:
        cg = (options.get("column_groups") or [{}])[0]
        p_to = fields.Date.to_date((cg.get("date") or options["date"])["date_to"])
        all_items = self._query_deferred_lines(report, options)
        if options.get("show_generated_deferrals"):
            hidden_generated = []
        else:
            _kept, hidden_generated = self._split_generated_deferrals(all_items, p_to)
        if hidden_generated and not options.get("show_generated_deferrals"):
            warnings.append(
                {
                    "id": "deferred_already_generated",
                    "level": "info",
                    "message": self.env._(
                        "%s deferred line(s) are hidden because deferral entries "
                        "were already generated.",
                        len(hidden_generated),
                    ),
                    "action_text": self.env._("Show already generated deferrals"),
                    "option_toggle": {
                        "key": "show_generated_deferrals",
                        "value": True,
                    },
                }
            )
        if len(options.get("company_ids") or []) != 1:
            return
        acc = self._get_deferred_accounts(report, options)
        if not acc:
            return
        dom = report._get_deferred_lines_without_deferral_entry_domain(options, acc)
        lines = self.env["account.move.line"].search(dom)
        if not lines:
            return
        action = report.open_deferred_lines_without_deferral_entry(
            options, {"account_id": acc.id, "kind": self._deferred_kind}
        )
        action["context"] = {**(action.get("context") or {}), "create": False}
        warnings.append(
            {
                "id": "deferred_account_without_deferral_entry",
                "level": "warning",
                "message": self.env._(
                    "Journal items exist in the default deferred account (%s) "
                    "without a deferral entry.",
                    acc.display_name,
                ),
                "action_text": self.env._("Journal Items"),
                "action": action,
            }
        )

    def _dynamic_lines_generator(self, report, options: dict) -> list[dict]:
        cols = options["columns"]
        keys = (
            "total",
            "not_started",
            "before",
            "current",
            "recognized",
            "within_12m",
            "after_12m",
        )
        items = self._get_lines(report, options)
        if not items:
            return []
        lines = []
        grand = {k: 0.0 for k in keys}
        if options.get("deferred_grouping") == "entry":
            for it in items:
                for k in keys:
                    grand[k] += it["buckets"][k]
                lines.append(
                    {
                        "id": encode_line_id(
                            [(f"def_{self._deferred_kind}", "account.move.line", it["aml"].id)]
                        ),
                        "name": it["label"],
                        "level": 1,
                        "model": "account.move",
                        "res_id": it["aml"].move_id.id,
                        "columns": [
                            report._make_cell(
                                it["buckets"][k],
                                cols[i],
                                options,
                                extra={"auditable": True, "domain": [("id", "=", it["aml"].id)]},
                            )
                            for i, k in enumerate(keys)
                        ],
                    }
                )
        else:
            grouped: dict[int, dict] = {}
            for it in items:
                slot = grouped.setdefault(
                    it["account_id"],
                    {"label": it["account_label"], "ids": [], "b": {k: 0.0 for k in keys}},
                )
                slot["ids"].append(it["aml"].id)
                for k in keys:
                    slot["b"][k] += it["buckets"][k]
                    grand[k] += it["buckets"][k]
            for aid, g in sorted(grouped.items(), key=lambda kv: kv[1]["label"]):
                lines.append(
                    {
                        "id": encode_line_id(
                            [(f"def_{self._deferred_kind}", "account.account", aid)]
                        ),
                        "name": g["label"],
                        "level": 1,
                        "model": "account.account",
                        "res_id": aid,
                        "columns": [
                            report._make_cell(
                                g["b"][k],
                                cols[i],
                                options,
                                extra={"auditable": True, "domain": [("id", "in", g["ids"])]},
                            )
                            for i, k in enumerate(keys)
                        ],
                    }
                )
        lines.append(
            {
                "id": encode_line_id([(f"def_tot_{self._deferred_kind}", None, None)]),
                "name": self.env._("Total"),
                "level": 0,
                "is_total": True,
                "columns": [
                    report._make_cell(grand[k], cols[i], options) for i, k in enumerate(keys)
                ],
            }
        )
        return lines

    def action_generate_deferral_entry(self, report, options: dict, action_param=None) -> dict:
        comp = self.env["res.company"].browse(options["main_company_id"])
        items = self._get_lines(report, options)
        if not items:
            raise UserError(
                self.env._("No deferred items with active schedules were found for this period.")
            )
        journal = self.env["account.journal"].search(
            [("company_id", "=", comp.id), ("type", "=", "general")], limit=1
        )
        if not journal:
            raise UserError(
                self.env._("No miscellaneous journal is available to post the deferral entry.")
            )
        def_type = "liability_current" if self._deferred_kind == "revenue" else "asset_prepayments"
        def_acc = self.env["account.account"].search(
            [("company_ids", "in", [comp.id]), ("account_type", "=", def_type)], limit=1
        )
        if not def_acc:
            raise UserError(
                self.env._(
                    "Configure a deferral balance-sheet account before generating deferral entries."
                )
            )
        created_moves = self.env["account.move"]
        for it in items:
            aml = it["aml"]
            total = aml._get_deferral_deductible_balance()
            if self._deferred_kind == "revenue":
                total = -total
            if comp.currency_id.is_zero(total):
                continue
            item_moves = self.env["account.move"]
            schedule = self._build_deferral_schedule(
                total, aml.deferred_start_date, aml.deferred_end_date, comp
            )
            if not schedule:
                continue
            acc = aml.account_id
            is_revenue = self._deferred_kind == "revenue"
            deferred_move = (
                self.env["account.move"]
                .with_company(comp)
                .create(
                    {
                        "move_type": "entry",
                        "journal_id": journal.id,
                        "date": aml.deferred_start_date,
                        "deferral_type": "deferred",
                        "is_deferral_entry": True,
                        "deferral_origin_move_id": aml.move_id.id,
                        "ref": self.env._(
                            "Deferred %s (%s)",
                            self._deferred_kind.title(),
                            aml.label or aml.move_id.name,
                        ),
                        "line_ids": [
                            Command.create(
                                {
                                    "name": it["label"],
                                    "account_id": acc.id if is_revenue else def_acc.id,
                                    "debit": total,
                                    "credit": 0.0,
                                }
                            ),
                            Command.create(
                                {
                                    "name": it["label"],
                                    "account_id": def_acc.id if is_revenue else acc.id,
                                    "debit": 0.0,
                                    "credit": total,
                                }
                            ),
                        ],
                    }
                )
            )
            deferred_move.action_post()
            created_moves |= deferred_move
            item_moves |= deferred_move
            remaining = total
            for p_date, p_amount in schedule:
                if comp.currency_id.is_zero(remaining):
                    break
                amt = remaining if p_date == schedule[-1][0] else p_amount
                amt = min(abs(remaining), abs(amt)) * (1 if remaining >= 0 else -1)
                if comp.currency_id.is_zero(amt):
                    continue
                recognition_move = (
                    self.env["account.move"]
                    .with_company(comp)
                    .create(
                        {
                            "move_type": "entry",
                            "journal_id": journal.id,
                            "date": p_date,
                            "deferral_type": "recognition",
                            "is_deferral_entry": True,
                            "deferral_origin_move_id": aml.move_id.id,
                            "ref": self.env._(
                                "Deferred %s Recognition (%s)",
                                self._deferred_kind.title(),
                                p_date,
                            ),
                            "line_ids": [
                                Command.create(
                                    {
                                        "name": it["label"],
                                        "account_id": def_acc.id if is_revenue else acc.id,
                                        "debit": amt,
                                        "credit": 0.0,
                                    }
                                ),
                                Command.create(
                                    {
                                        "name": it["label"],
                                        "account_id": acc.id if is_revenue else def_acc.id,
                                        "debit": 0.0,
                                        "credit": amt,
                                    }
                                ),
                            ],
                        }
                    )
                )
                recognition_move.action_post()
                created_moves |= recognition_move
                item_moves |= recognition_move
                remaining -= amt
            aml.sudo().write({"deferral_move_ids": [Command.link(m.id) for m in item_moves]})
            aml.move_id.sudo().write({"deferral_type": "original", "is_deferral_entry": True})
        if not created_moves:
            raise UserError(
                self.env._("The current period recognition amount is zero; no entry was created.")
            )
        first = created_moves.sorted("id")[:1]
        return {
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "res_id": first.id,
            "view_mode": "form",
            "views": [(False, "form")],
        }

    def _build_deferral_schedule(self, total, start_date, end_date, comp) -> list:
        import calendar
        s_dt = fields.Date.to_date(start_date)
        e_dt = fields.Date.to_date(end_date)
        if not s_dt or not e_dt or e_dt < s_dt:
            return []
        span = max(1, (e_dt - s_dt).days + 1)
        periods = []
        cur = s_dt
        while cur <= e_dt:
            last_day = calendar.monthrange(cur.year, cur.month)[1]
            p_end = min(date(cur.year, cur.month, last_day), e_dt)
            days = max(1, (p_end - cur).days + 1)
            periods.append((cur, p_end, days))
            cur = p_end + timedelta(days=1)
        schedule = []
        allocated = 0.0
        for idx, (_p_start, p_end, days) in enumerate(periods):
            if idx == len(periods) - 1:
                amt = total - allocated
            else:
                amt = total * (days / span)
            allocated += amt
            schedule.append((p_end, amt))
        return schedule


class DeferredExpenseHandler(models.AbstractModel):
    _name = "account.deferred.expense.report.handler"
    _inherit = ["account.deferred.report.handler"]
    _description = "Deferred Expense Report Handler"
    _deferred_kind = "expense"


class DeferredRevenueHandler(models.AbstractModel):
    _name = "account.deferred.revenue.report.handler"
    _inherit = ["account.deferred.report.handler"]
    _description = "Deferred Revenue Report Handler"
    _deferred_kind = "revenue"


class BankReconciliationReportHandler(models.AbstractModel):
    _name = "account.bank.reconciliation.report.handler"
    _inherit = ["account.report.custom.handler"]
    _description = "Bank Reconciliation Summary Handler"
    _handles_growth_internally = True

    def action_open_statement_widget(self, report, options: dict, params: dict) -> dict:
        ids = params.get("statement_line_ids") or []
        j_ids = options.get("selected_journal_ids") or []
        journal = (
            self.env["account.journal"].browse(j_ids[:1]).exists()
            if j_ids
            else self.env["account.journal"]
        )
        context = {
            "create": False,
            "default_journal_id": journal.id if journal else False,
        }
        if journal:
            context["search_default_journal_id"] = journal.id
        name = params.get("name") or self.env._("Bank Statements")
        st_line = self.env["account.bank.statement.line"]
        if hasattr(st_line, "_action_open_bank_reconciliation_widget"):
            return st_line._action_open_bank_reconciliation_widget(
                default_context=context,
                extra_domain=[("id", "in", ids or [-1])],
                name=name,
            )
        return {
            "type": "ir.actions.act_window",
            "name": name,
            "res_model": "account.bank.statement.line",
            "view_mode": "list,form",
            "views": [(False, "list"), (False, "form")],
            "domain": [("id", "in", ids or [-1])],
            "context": context,
        }

    def _custom_options_initializer(self, report, options: dict, previous_options=None) -> None:
        options["show_currency_symbol"] = True
        options["highlight_negative"] = True
        options["column_headers"] = []
        options["columns"] = [
            {
                "name": self.env._("Balance"),
                "expression_label": "balance",
                "figure_type": "monetary",
                "shaded": False,
            }
        ]

    def _dynamic_lines_generator(self, report, options: dict) -> list[dict]:
        cols = options["columns"]
        cg = options["column_groups"][0]
        as_of = fields.Date.to_date(cg["date"]["date_to"])
        j_ids = options.get("selected_journal_ids")
        journal = (
            self.env["account.journal"].browse(j_ids[:1]).exists()
            if j_ids
            else self.env["account.journal"].search(
                [("company_id", "in", options["company_ids"]), ("type", "=", "bank")], limit=1
            )
        )
        if not journal or not journal.default_account_id:
            return []
        gl_bal, _gc, _gr = report._fetch_aml_totals(
            [("account_id", "=", journal.default_account_id.id)], options, cg, "from_beginning"
        )
        stmt_lines = self.env["account.bank.statement.line"].search(
            [("journal_id", "=", journal.id), ("date", "<=", as_of)], order="date asc, id asc"
        )
        stmt_end = sum(stmt_lines.mapped("amount"))
        unrec_stmt = sum(stmt_lines.filtered(lambda s: not s.is_reconciled).mapped("amount"))
        outstanding = stmt_end - gl_bal - unrec_stmt
        return [
            {
                "id": encode_line_id([("brec_gl", None, journal.id)]),
                "name": self.env._(
                    "Balance in General Ledger (%s)", journal.default_account_id.display_name
                ),
                "level": 0,
                "is_section_bar": True,
                "columns": [report._make_cell(gl_bal, cols[0], options)],
            },
            {
                "id": encode_line_id([("brec_unrec", None, journal.id)]),
                "name": self.env._("Unreconciled Bank Statement Lines"),
                "level": 1,
                "columns": [report._make_cell(unrec_stmt, cols[0], options)],
            },
            {
                "id": encode_line_id([("brec_out", None, journal.id)]),
                "name": self.env._("Outstanding Payments / Receipts"),
                "level": 1,
                "columns": [report._make_cell(outstanding, cols[0], options)],
            },
            {
                "id": encode_line_id([("brec_stmt", None, journal.id)]),
                "name": self.env._("Statement Ending Balance"),
                "level": 0,
                "is_total": True,
                "columns": [report._make_cell(stmt_end, cols[0], options)],
            },
        ]


class EcSalesCommonHandler(models.AbstractModel):
    _name = "account.ec.sales.report.handler.common"
    _inherit = ["account.report.custom.handler"]
    _description = "EC Sales List Common Handler"
    _handles_growth_internally = True

    def _get_ec_sales_taxes_to_include(self, report, options: dict) -> tuple:
        tags = self.env["account.tax"].search(
            [("type_tax_use", "=", "sale"), ("active", "=", True)]
        )
        return tuple(tags.ids) or ()

    def _customize_warnings(self, report, options: dict, warnings: list[dict]) -> None:
        taxes = self._get_ec_sales_taxes_to_include(report, options)
        if not taxes:
            warnings.append(
                {
                    "id": "sales_report_warning_no_taxes_to_include",
                    "level": "warning",
                    "alert_type": "warning",
                    "message": self.env._(
                        "No EC sales taxes are included; the report may be empty."
                    ),
                }
            )

    def _custom_options_initializer(self, report, options: dict, previous_options=None) -> None:
        options["column_headers"] = []
        options["columns"] = [
            {
                "name": self.env._("Country Code"),
                "expression_label": "country",
                "figure_type": "string",
                "shaded": False,
            },
            {
                "name": self.env._("VAT Number"),
                "expression_label": "vat",
                "figure_type": "string",
                "shaded": True,
            },
            {
                "name": self.env._("Amount"),
                "expression_label": "amount",
                "figure_type": "monetary",
                "shaded": False,
            },
        ]

    def _dynamic_lines_generator(self, report, options: dict) -> list[dict]:
        cols = options["columns"]
        comp = self.env["res.company"].browse(options["main_company_id"])
        cg = options["column_groups"][0]
        dom = [
            ("account_id.account_type", "=", "income"),
            ("partner_id.country_id", "!=", comp.country_id.id),
            ("partner_id.vat", "!=", False),
        ]
        _t, _c, rows = report._fetch_aml_totals(dom, options, cg, "strict_range")
        by_partner = {}
        for r in rows:
            pid = r["partner_id"]
            if pid:
                by_partner[pid] = by_partner.get(pid, 0.0) - r["balance"]
        out = []
        for pid, amt in sorted(by_partner.items()):
            partner = self.env["res.partner"].browse(pid)
            out.append(
                {
                    "id": encode_line_id([("ec", "res.partner", pid)]),
                    "name": partner.display_name,
                    "level": 1,
                    "columns": [
                        report._make_cell(partner.country_id.code or "", cols[0], options),
                        report._make_cell(partner.vat or "", cols[1], options),
                        report._make_cell(amt, cols[2], options),
                    ],
                }
            )
        return out


class EcSalesWithTaxesHandler(models.AbstractModel):
    _name = "account.ec.sales.with.taxes.report.handler"
    _inherit = ["account.ec.sales.report.handler.common"]
    _description = "EC Sales List Tax-Based Handler"


class EcSalesWithTagsHandler(models.AbstractModel):
    _name = "account.ec.sales.with.tags.report.handler"
    _inherit = ["account.ec.sales.report.handler.common"]
    _description = "EC Sales List Tag-Based Handler"


class IntercoComparisonHandler(models.AbstractModel):
    _name = "account.interco.comparison.report.handler"
    _inherit = ["account.report.custom.handler"]
    _description = "Intercompany Balance Comparison Handler"
    _handles_growth_internally = True

    def _custom_options_initializer(self, report, options: dict, previous_options=None) -> None:
        options["column_headers"] = []
        options["columns"] = [
            {
                "name": self.env._("Receivable / Asset"),
                "expression_label": "debit_bal",
                "figure_type": "monetary",
                "shaded": False,
            },
            {
                "name": self.env._("Payable / Liability"),
                "expression_label": "credit_bal",
                "figure_type": "monetary",
                "shaded": True,
            },
            {
                "name": self.env._("Difference"),
                "expression_label": "diff",
                "figure_type": "monetary",
                "shaded": False,
            },
        ]

    def _dynamic_lines_generator(self, report, options: dict) -> list[dict]:
        cols = options["columns"]
        comps = self.env["res.company"].browse(options["company_ids"])
        if len(comps) < 2:
            return []
        comp_partners = comps.mapped("partner_id").ids
        cg = options["column_groups"][0]
        _t, _c, rows = report._fetch_aml_totals(
            [("partner_id", "in", comp_partners)], options, cg, "from_beginning"
        )
        pairs: dict[tuple[str, str], list[float]] = {}
        for r in rows:
            c_name = self.env["res.company"].browse(r["company_id"]).name
            key = tuple(sorted((c_name, r["partner_name"])))
            slot = pairs.setdefault(key, [0.0, 0.0])
            if r["balance"] >= 0:
                slot[0] += r["balance"]
            else:
                slot[1] += r["balance"]
        return [
            {
                "id": encode_line_id([("interco", None, f"{a}_{b}")]),
                "name": f"{a} ↔ {b}",
                "level": 1,
                "columns": [
                    report._make_cell(vals[0], cols[0], options),
                    report._make_cell(vals[1], cols[1], options),
                    report._make_cell(vals[0] + vals[1], cols[2], options),
                ],
            }
            for (a, b), vals in sorted(pairs.items())
        ]


class AccrualReportHandler(models.AbstractModel):
    _name = "account.accrual.report.handler"
    _inherit = ["account.report.custom.handler"]
    _description = "Accrual Entries List Handler"
    _handles_growth_internally = True

    # Order of the accrual buckets, shared with the purchase/sale bridges.
    ACCRUAL_SECTIONS = (
        ("bill_to_receive", "Bills to Receive"),
        ("billed_not_received", "Billed Not Received"),
        ("invoice_to_be_issued", "Invoices to Be Issued"),
        ("invoiced_not_delivered", "Invoiced Not Delivered"),
    )

    def _custom_options_initializer(self, report, options: dict, previous_options=None) -> None:
        options["column_headers"] = []
        options["columns"] = [
            {
                "name": self.env._("Date"),
                "expression_label": "date",
                "figure_type": "string",
                "shaded": False,
            },
            {
                "name": self.env._("Entry"),
                "expression_label": "move",
                "figure_type": "string",
                "shaded": True,
            },
            {
                "name": self.env._("Account"),
                "expression_label": "account",
                "figure_type": "string",
                "shaded": False,
            },
            {
                "name": self.env._("Balance"),
                "expression_label": "balance",
                "figure_type": "monetary",
                "shaded": True,
            },
        ]
        options["accrual_mode"] = True

    def _accrual_candidate_lines(self, comp, target_date):
        getter = getattr(comp, "_get_accrual_candidate_lines", None)
        if not getter:
            return {}
        try:
            return getter(date=target_date) or {}
        except TypeError:
            return getter(target_date) or {}

    def _accrual_line_account(self, order_line):
        product = getattr(order_line, "product_id", False)
        order = getattr(order_line, "order_id", False)
        if not product:
            return ""
        try:
            accounts = product.with_company(
                getattr(order, "company_id", self.env.company)
            ).product_tmpl_id.get_product_accounts(
                fiscal_pos=getattr(order, "fiscal_position_id", False)
            )
            is_purchase = getattr(order, "_name", "") == "purchase.order"
            acc = accounts.get("expense" if is_purchase else "income")
            return f"{acc.code} {acc.name}".strip() if acc else ""
        except Exception:
            return ""

    def _accrual_line_date(self, order_line):
        order = getattr(order_line, "order_id", False)
        if order:
            order_date = getattr(order, "date_order", False) or getattr(
                order, "date_approve", False
            )
            if order_date:
                return fields.Date.to_date(order_date)
        return fields.Date.context_today(self)

    def _dynamic_lines_generator(self, report, options: dict) -> list[dict]:
        cols = options["columns"]
        comp = self.env["res.company"].browse(options["main_company_id"])
        target_date = fields.Date.to_date(
            (options.get("date") or {}).get("date_to")
            or (options.get("date") or {}).get("date_from")
        )
        candidates = self._accrual_candidate_lines(comp, target_date)
        if not candidates:
            return []
        lines = []
        grand_total = 0.0
        for mode, label in self.ACCRUAL_SECTIONS:
            bucket = candidates.get(mode)
            recs = bucket if bucket is not None and hasattr(bucket, "ids") else []
            if not recs:
                continue
            section_total = 0.0
            rows = []
            for order_line in recs:
                amount = float(getattr(order_line, "amount_to_invoice_at_date", 0.0) or 0.0)
                if self.env.company.currency_id.is_zero(amount):
                    continue
                order = getattr(order_line, "order_id", False)
                order_name = order.display_name if order else ""
                line_name = getattr(order_line, "name", "") or getattr(
                    order_line, "display_name", ""
                )
                rows.append(
                    {
                        "id": encode_line_id(
                            [
                                (
                                    f"accrual_{mode}",
                                    order_line._name,
                                    order_line.id,
                                )
                            ]
                        ),
                        "name": f"{order_name} — {line_name}".strip(" —"),
                        "level": 2,
                        "model": order_line._name,
                        "res_id": order_line.id,
                        "caret_options": [
                            {
                                "label": self.env._("Open Order"),
                                "action": "open_record",
                                "model": "purchase.order" if (
                                    order and order._name == "purchase.order"
                                ) else "sale.order",
                                "res_id": order.id if order else False,
                            }
                        ]
                        if order
                        else [],
                        "columns": [
                            report._make_cell(
                                fields.Date.to_string(self._accrual_line_date(order_line)),
                                cols[0],
                                options,
                            ),
                            report._make_cell(
                                order_name, cols[1], options
                            ),
                            report._make_cell(
                                self._accrual_line_account(order_line), cols[2], options
                            ),
                            report._make_cell(amount, cols[3], options),
                        ],
                    }
                )
                section_total += amount
            if not rows:
                continue
            grand_total += section_total
            lines.append(
                {
                    "id": encode_line_id([(f"accrual_hdr_{mode}", None, None)]),
                    "name": label,
                    "level": 0,
                    "is_section_bar": True,
                    "unfoldable": False,
                    "columns": [
                        report._make_cell("", cols[i], options)
                        if i < 3
                        else report._make_cell(section_total, cols[3], options)
                        for i in range(len(cols))
                    ],
                }
            )
            lines.extend(rows)
        if not lines:
            return []
        lines.append(
            {
                "id": encode_line_id([("accrual_total", None, None)]),
                "name": self.env._("Total"),
                "level": 0,
                "is_total": True,
                "columns": [
                    report._make_cell("", cols[i], options)
                    if i < 3
                    else report._make_cell(grand_total, cols[3], options)
                    for i in range(len(cols))
                ],
            }
        )
        return lines
