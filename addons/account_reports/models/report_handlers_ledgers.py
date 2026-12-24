# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models
from odoo.tools.misc import format_date

from .account_report_engine import encode_line_id, parse_line_id
from .report_handlers_core import EXPENSE_TYPES, INCOME_TYPES

PNL_TYPES = set(INCOME_TYPES + EXPENSE_TYPES)


def _selected_partner_account_domain(options: dict) -> list:
    items = options.get("account_type") or []
    sel = {it["id"] for it in items if it.get("selected")}
    if not sel or len(sel) == 4:
        return [("account_id.account_type", "in", ("asset_receivable", "liability_payable"))]
    clauses = []
    if "trade_receivable" in sel:
        clauses.append(
            [
                ("account_id.account_type", "=", "asset_receivable"),
                ("account_id.non_trade", "=", False),
            ]
        )
    if "non_trade_receivable" in sel:
        clauses.append(
            [
                ("account_id.account_type", "=", "asset_receivable"),
                ("account_id.non_trade", "=", True),
            ]
        )
    if "trade_payable" in sel:
        clauses.append(
            [
                ("account_id.account_type", "=", "liability_payable"),
                ("account_id.non_trade", "=", False),
            ]
        )
    if "non_trade_payable" in sel:
        clauses.append(
            [
                ("account_id.account_type", "=", "liability_payable"),
                ("account_id.non_trade", "=", True),
            ]
        )
    dom = ["|"] * (len(clauses) - 1)
    for cl in clauses:
        dom.extend(["&", *cl])
    return dom


class GeneralLedgerHandler(models.AbstractModel):
    _name = "account.general.ledger.report.handler"
    _inherit = ["account.report.custom.handler"]
    _description = "General Ledger Report Handler"
    _handles_growth_internally = True

    def _custom_options_initializer(self, report, options: dict, previous_options=None) -> None:
        options["show_currency_symbol"] = True
        options["highlight_negative"] = True
        options["search_bar"] = True
        options["column_headers"] = []
        configured = [
            {
                "name": col.name,
                "expression_label": col.expression_label,
                "figure_type": col.figure_type,
                "sortable": bool(col.sortable),
                "blank_if_zero": bool(col.blank_if_zero),
            }
            for col in report.column_ids.sorted(key=lambda c: (c.sequence, c.id))
        ]
        options["columns"] = configured or [
            {
                "name": self.env._("Date"),
                "expression_label": "date",
                "figure_type": "string",
                "shaded": False,
            },
            {
                "name": self.env._("Partner"),
                "expression_label": "partner_name",
                "figure_type": "string",
                "shaded": True,
            },
            {
                "name": self.env._("Currency"),
                "expression_label": "amount_currency",
                "figure_type": "string",
                "shaded": False,
            },
            {
                "name": self.env._("Debit"),
                "expression_label": "debit",
                "figure_type": "monetary",
                "shaded": True,
            },
            {
                "name": self.env._("Credit"),
                "expression_label": "credit",
                "figure_type": "monetary",
                "shaded": False,
            },
            {
                "name": self.env._("Balance"),
                "expression_label": "balance",
                "figure_type": "monetary",
                "shaded": True,
            },
        ]
        if not any(
            b.get("action_param") == "generate_csv_export" for b in options.get("cog_buttons") or []
        ):
            options.setdefault("cog_buttons", []).append(
                {
                    "name": self.env._("CSV"),
                    "sequence": 30,
                    "action": "export_file",
                    "action_param": "generate_csv_export",
                }
            )

    def _initial_by_account(
        self, report, options: dict, cg: dict
    ) -> dict[int, tuple[float, float, float]]:
        unaffected_types = ("equity_unaffected", "equity_retained")
        _t1, _c1, bs_rows = report._fetch_aml_totals(
            [
                (
                    "account_id.account_type",
                    "not in",
                    list(PNL_TYPES) + list(unaffected_types),
                )
            ],
            options,
            cg,
            "to_beginning_of_period",
        )
        d_from = fields.Date.to_date(cg["date"]["date_from"])
        fy_start = self.env.company.compute_fiscalyear_dates(d_from)["date_from"]
        pnl_rows = []
        if d_from > fy_start:
            pnl_cg = {
                **cg,
                "date": {**cg["date"], "date_from": str(fy_start), "date_to": str(d_from)},
            }
            _t2, _c2, raw_pnl = report._fetch_aml_totals(
                [
                    (
                        "account_id.account_type",
                        "in",
                        list(PNL_TYPES) + list(unaffected_types),
                    ),
                    ("date", "<", d_from),
                ],
                options,
                pnl_cg,
                "strict_range",
            )
            pnl_rows = raw_pnl
        init_map: dict[int, list[float]] = {}
        for r in bs_rows + pnl_rows:
            slot = init_map.setdefault(r["account_id"], [0.0, 0.0, 0.0])
            slot[0] += r["debit"]
            slot[1] += r["credit"]
            slot[2] += r["balance"]
        return {k: (v[0], v[1], v[2]) for k, v in init_map.items()}

    def _prior_earnings_totals(self, report, options: dict, cg: dict) -> tuple[float, float, float]:
        _t, _c, rows = report._fetch_aml_totals(
            [
                (
                    "account_id.account_type",
                    "in",
                    list(PNL_TYPES) + ["equity_unaffected", "equity_retained"],
                )
            ],
            options,
            cg,
            "to_beginning_of_fiscalyear",
        )
        return (
            sum(r["debit"] for r in rows),
            sum(r["credit"] for r in rows),
            sum(r["balance"] for r in rows),
        )

    def _expand_account_lines(
        self, report, options: dict, line_dict_id: str, progress=None, offset: int = 0
    ) -> list[dict]:
        parts = parse_line_id(line_dict_id)
        acc_id = next(
            (rid for _mk, mn, rid in parts if mn == "account.account" and isinstance(rid, int)),
            None,
        )
        if not acc_id:
            return []
        cg = options["column_groups"][0]
        cols = options["columns"]
        init_dr, init_cr, init_bal = self._initial_by_account(report, options, cg).get(
            acc_id, (0.0, 0.0, 0.0)
        )
        _t, _c, rows = report._fetch_aml_totals(
            [("account_id", "=", acc_id)], options, cg, "strict_range"
        )
        main_curr = self.env["res.company"].browse(options["main_company_id"]).currency_id
        limit = int(options.get("load_more_limit") or 500)
        running = init_bal
        for r in rows[:offset]:
            running += r["balance"]
        page = rows[offset : offset + limit]
        out = []
        def _cell_for(col: dict, r: dict | None, running_val: float, acc_id: int):
            elbl = col.get("expression_label")
            if r is None:
                if elbl == "debit":
                    return report._make_cell(init_dr, col, options)
                if elbl == "credit":
                    return report._make_cell(init_cr, col, options)
                if elbl == "balance":
                    return report._make_cell(init_bal, col, options)
                return report._make_cell("", col, options)
            curr_txt = ""
            if r["currency_id"] and r["currency_id"] != main_curr.id:
                rc = self.env["res.currency"].browse(r["currency_id"])
                curr_txt = f"{rc.symbol} {r['amount_currency']:,.{rc.decimal_places}f}"
            extra = None
            if elbl in ("debit", "credit") and r.get("id"):
                extra = {"auditable": True, "domain": [("id", "=", r["id"])]}
            val = {
                "date": format_date(self.env, r["date"]),
                "partner_name": r["partner_name"],
                "amount_currency": curr_txt,
                "debit": r["debit"],
                "credit": r["credit"],
                "balance": running_val,
                "journal_code": r["journal_code"],
                "journal_name": r["journal_name"],
                "account_code": r["account_code"],
                "account_name": r["account_name"],
            }.get(elbl, "")
            return report._make_cell(val, col, options, extra=extra)
        if offset == 0 and (abs(init_dr) > 1e-9 or abs(init_cr) > 1e-9 or abs(init_bal) > 1e-9):
            out.append(
                {
                    "id": f"{line_dict_id}|init~~",
                    "name": self.env._("Initial Balance"),
                    "level": 3,
                    "parent_id": line_dict_id,
                    "columns": [_cell_for(col, None, 0.0, acc_id) for col in cols],
                }
            )
        for r in page:
            running += r["balance"]
            lbl = (
                f"{r['move_name']} {r['name']}".strip()
                if r["name"] != r["move_name"]
                else r["move_name"]
            )
            out.append(
                {
                    "id": encode_line_id(
                        [(None, "account.account", acc_id), (None, "account.move.line", r["id"])]
                    ),
                    "name": lbl,
                    "level": 3,
                    "parent_id": line_dict_id,
                    "model": "account.move",
                    "res_id": r["move_id"],
                    "annotatable": True,
                    "caret_options": [
                        {
                            "label": self.env._("View Journal Entry"),
                            "action": "open_journal_entry",
                            "move_id": r["move_id"],
                        }
                    ],
                    "columns": [_cell_for(col, r, running, acc_id) for col in cols],
                }
            )
        if offset + limit < len(rows):
            out.append(
                {
                    "id": f"{line_dict_id}|load_more~~{offset + limit}",
                    "name": self.env._("Load more... (%s remaining)", len(rows) - offset - limit),
                    "level": 3,
                    "parent_id": line_dict_id,
                    "is_load_more": True,
                    "offset": offset + limit,
                    "expand_function": "_expand_account_lines",
                    "columns": [{"name": "", "no_format": None, "is_zero": True} for _ in cols],
                }
            )
        return out

    def _dynamic_lines_generator(self, report, options: dict) -> list[dict]:
        cg = options["column_groups"][0]
        cols = options["columns"]
        init_map = self._initial_by_account(report, options, cg)
        _t, _c, period_rows = report._fetch_aml_totals([], options, cg, "strict_range")
        per_map: dict[int, list[float]] = {}
        for r in period_rows:
            slot = per_map.setdefault(r["account_id"], [0.0, 0.0, 0.0])
            slot[0] += r["debit"]
            slot[1] += r["credit"]
            slot[2] += r["balance"]
        acc_ids = sorted(set(init_map) | set(per_map))
        accounts = (
            self.env["account.account"].browse(acc_ids).sorted(key=lambda a: (a.code or "", a.id))
        )
        unfolded = set(options.get("unfolded_lines") or [])
        unfold_all = bool(options.get("unfold_all"))
        d_from, d_to = report._resolve_date_scope(cg["date"], "strict_range")
        lines = []
        tot_dr = tot_cr = tot_bal = 0.0
        first_journal_by_acc: dict[int, tuple[str, str]] = {}
        for r in period_rows:
            aid = r["account_id"]
            if aid not in first_journal_by_acc:
                first_journal_by_acc[aid] = (
                    r.get("journal_code") or "",
                    r.get("journal_name") or "",
                )

        def _row_cells(acc, values: dict) -> list[dict]:
            cells = []
            for col in cols:
                elbl = col.get("expression_label")
                extra = None
                if elbl in ("debit", "credit", "balance") and acc is not None:
                    extra = {"auditable": True, "domain": audit_dom, "name": title}
                val = values.get(elbl, "")
                cells.append(report._make_cell(val, col, options, extra=extra))
            return cells
        for acc in accounts:
            idr, icr, ibal = init_map.get(acc.id, (0.0, 0.0, 0.0))
            pdr, pcr, pbal = per_map.get(acc.id, (0.0, 0.0, 0.0))
            dr, cr, bal = idr + pdr, icr + pcr, ibal + pbal
            tot_dr += dr
            tot_cr += cr
            tot_bal += bal
            lid = encode_line_id([(None, "account.account", acc.id)])
            is_open = unfold_all or lid in unfolded
            title = f"{acc.code} {acc.name}".strip()
            audit_dom = [
                ("account_id", "=", acc.id),
                ("date", "<=", str(d_to)),
                ("company_id", "in", options["company_ids"]),
            ]
            if not options.get("all_entries"):
                audit_dom.append(("parent_state", "=", "posted"))
            jcode, jname = first_journal_by_acc.get(acc.id, ("", ""))
            row = {
                "id": lid,
                "name": title,
                "level": 1,
                "unfoldable": True,
                "unfolded": is_open,
                "expand_function": "_expand_account_lines",
                "model": "account.account",
                "res_id": acc.id,
                "annotatable": True,
                "inline_pills": [
                    {
                        "label": self.env._("Journal Items"),
                        "action": "audit",
                        "domain": audit_dom,
                        "name": title,
                    }
                ],
                "columns": _row_cells(
                    acc,
                    {
                        "debit": dr,
                        "credit": cr,
                        "balance": bal,
                        "journal_code": jcode,
                        "journal_name": jname,
                        "account_code": acc.code or "",
                        "account_name": acc.name or "",
                    },
                ),
            }
            if is_open and options.get("totals_below_sections"):
                row["columns"] = [
                    {"name": "", "no_format": None, "is_zero": True, "shaded": c.get("shaded")}
                    for c in cols
                ]
            lines.append(row)
            if is_open:
                children = self._expand_account_lines(report, options, lid, offset=0)
                lines.extend(children)
                if options.get("totals_below_sections"):
                    lines.append(
                        {
                            "id": f"{lid}|total~~",
                            "name": self.env._("Total %s", title),
                            "level": 1,
                            "is_total": True,
                            "parent_id": lid,
                            "columns": _row_cells(
                                None,
                                {
                                    "debit": dr,
                                    "credit": cr,
                                    "balance": bal,
                                    "journal_code": jcode,
                                    "journal_name": jname,
                                    "account_code": acc.code or "",
                                    "account_name": acc.name or "",
                                },
                            ),
                        }
                    )
        bf_dr, bf_cr, bf_bal = self._prior_earnings_totals(report, options, cg)
        if abs(bf_dr) > 1e-9 or abs(bf_cr) > 1e-9:
            tot_dr += bf_dr
            tot_cr += bf_cr
            tot_bal += bf_bal
            lines.append(
                {
                    "id": encode_line_id([("brought_forward", None, None)]),
                    "name": self.env._("Result Brought Forward"),
                    "level": 1,
                    "columns": _row_cells(
                        None, {"debit": bf_dr, "credit": bf_cr, "balance": bf_bal}
                    ),
                }
            )
        if lines:
            lines.append(
                {
                    "id": encode_line_id([("gl_total", None, None)]),
                    "name": self.env._("Total General Ledger"),
                    "level": 0,
                    "is_total": True,
                    "columns": _row_cells(
                        None, {"debit": tot_dr, "credit": tot_cr, "balance": tot_bal}
                    ),
                }
            )
        return lines


class TrialBalanceHandler(models.AbstractModel):
    _name = "account.trial.balance.report.handler"
    _inherit = ["account.report.custom.handler"]
    _description = "Trial Balance Report Handler"
    _handles_growth_internally = True

    def _custom_options_initializer(self, report, options: dict, previous_options=None) -> None:
        options["highlight_negative"] = True
        options["search_bar"] = True
        periods = options["comparison"]["periods"]
        top = [{"name": self.env._("Initial Balance"), "colspan": 1, "shaded": True}]
        leaf = [
            {
                "name": self.env._("Balance"),
                "expression_label": "init_balance",
                "figure_type": "monetary",
                "shaded": True,
            }
        ]
        for idx, per in enumerate(periods):
            top.append({"name": per["string"], "colspan": 2, "shaded": False})
            leaf.append(
                {
                    "name": self.env._("Debit"),
                    "expression_label": f"p{idx}_dr",
                    "figure_type": "monetary",
                    "shaded": False,
                }
            )
            leaf.append(
                {
                    "name": self.env._("Credit"),
                    "expression_label": f"p{idx}_cr",
                    "figure_type": "monetary",
                    "shaded": False,
                }
            )
        top.append({"name": self.env._("End Balance"), "colspan": 1, "shaded": True})
        leaf.append(
            {
                "name": self.env._("Balance"),
                "expression_label": "end_balance",
                "figure_type": "monetary",
                "shaded": True,
            }
        )
        options["column_headers"] = [top]
        options["columns"] = leaf

    def _dynamic_lines_generator(self, report, options: dict) -> list[dict]:
        gl = self.env["account.general.ledger.report.handler"]
        periods = options["comparison"]["periods"]
        earliest_cg = {
            **options["column_groups"][0],
            "date": min(periods, key=lambda p: p["date_from"]),
        }
        latest_cg = {
            **options["column_groups"][0],
            "date": max(periods, key=lambda p: p["date_to"]),
        }
        init_map = gl._initial_by_account(report, options, earliest_cg)
        per_maps = []
        acc_ids = set(init_map.keys())
        for per in periods:
            cg = {**options["column_groups"][0], "date": per}
            _t, _c, rows = report._fetch_aml_totals([], options, cg, "strict_range")
            pm: dict[int, list[float]] = {}
            for r in rows:
                s = pm.setdefault(r["account_id"], [0.0, 0.0, 0.0])
                s[0] += r["debit"]
                s[1] += r["credit"]
                s[2] += r["balance"]
            acc_ids.update(pm.keys())
            per_maps.append((per, pm))

        cols = options["columns"]
        accounts = (
            self.env["account.account"]
            .browse(sorted(acc_ids))
            .sorted(key=lambda a: (a.code or "", a.id))
        )
        lines = []
        totals = [0.0] * len(cols)
        for acc in accounts:
            ibal = init_map.get(acc.id, (0.0, 0.0, 0.0))[2]
            init_dom = [
                ("account_id", "=", acc.id),
                ("date", "<=", earliest_cg["date"]["date_from"]),
                ("company_id", "in", options["company_ids"]),
            ]
            if not options.get("all_entries"):
                init_dom.append(("parent_state", "=", "posted"))
            cells = [
                report._make_cell(
                    ibal,
                    cols[0],
                    options,
                    extra={
                        "auditable": True,
                        "domain": init_dom,
                        "column_group_key": options["column_groups"][0]["key"],
                        "date_from": earliest_cg["date"]["date_from"],
                        "date_to": earliest_cg["date"]["date_to"],
                        "cta_date_to": earliest_cg["date"]["date_to"],
                    },
                )
            ]
            totals[0] += ibal
            ci = 1
            for per, pm in per_maps:
                pdr, pcr, _pb = pm.get(acc.id, (0.0, 0.0, 0.0))
                dom = [
                    ("account_id", "=", acc.id),
                    ("date", ">=", per["date_from"]),
                    ("date", "<=", per["date_to"]),
                    ("company_id", "in", options["company_ids"]),
                ]
                if not options.get("all_entries"):
                    dom.append(("parent_state", "=", "posted"))
                cells.append(
                    report._make_cell(
                        pdr, cols[ci], options, extra={"auditable": True, "domain": dom}
                    )
                )
                cells.append(
                    report._make_cell(
                        pcr, cols[ci + 1], options, extra={"auditable": True, "domain": dom}
                    )
                )
                totals[ci] += pdr
                totals[ci + 1] += pcr
                ci += 2
            end_scope = "from_beginning" if acc.account_type not in PNL_TYPES else "from_fiscalyear"
            ebal, _ec, _er = report._fetch_aml_totals(
                [("account_id", "=", acc.id)], options, latest_cg, end_scope
            )
            cells.append(report._make_cell(ebal, cols[ci], options))
            totals[ci] += ebal
            lines.append(
                {
                    "id": encode_line_id([(None, "account.account", acc.id)]),
                    "name": f"{acc.code} {acc.name}".strip(),
                    "level": 1,
                    "model": "account.account",
                    "res_id": acc.id,
                    "annotatable": True,
                    "columns": cells,
                }
            )
        _bd, _bc, bf_bal = gl._prior_earnings_totals(report, options, earliest_cg)
        if abs(bf_bal) > 1e-9:
            bf_cells = [report._make_cell(bf_bal, cols[0], options)]
            totals[0] += bf_bal
            for ci in range(1, len(cols) - 1):
                bf_cells.append(report._make_cell(0.0, cols[ci], options))
            bf_cells.append(report._make_cell(bf_bal, cols[-1], options))
            totals[-1] += bf_bal
            lines.append(
                {
                    "id": encode_line_id([("tb_bf", None, None)]),
                    "name": self.env._("Result Brought Forward"),
                    "level": 1,
                    "columns": bf_cells,
                }
            )
        if lines:
            lines.append(
                {
                    "id": encode_line_id([("tb_total", None, None)]),
                    "name": self.env._("Total"),
                    "level": 0,
                    "is_total": True,
                    "columns": [
                        report._make_cell(totals[i], cols[i], options) for i in range(len(cols))
                    ],
                }
            )
        return lines


class JournalAuditHandler(models.AbstractModel):
    _name = "account.journal.report.handler"
    _inherit = ["account.report.custom.handler"]
    _description = "Journal Audit Report Handler"
    _handles_growth_internally = True

    def _custom_options_initializer(self, report, options: dict, previous_options=None) -> None:
        options["highlight_negative"] = True
        options["column_headers"] = []
        options["columns"] = [
            {
                "name": self.env._("Documents"),
                "expression_label": "doc_count",
                "figure_type": "integer",
                "shaded": False,
            },
            {
                "name": self.env._("To Review"),
                "expression_label": "to_review",
                "figure_type": "integer",
                "shaded": True,
            },
            {
                "name": self.env._("Debit"),
                "expression_label": "debit",
                "figure_type": "monetary",
                "shaded": False,
            },
            {
                "name": self.env._("Credit"),
                "expression_label": "credit",
                "figure_type": "monetary",
                "shaded": True,
            },
            {
                "name": self.env._("Balance"),
                "expression_label": "balance",
                "figure_type": "monetary",
                "shaded": False,
            },
        ]

    def _expand_journal_lines(
        self, report, options: dict, line_dict_id: str, progress=None, offset: int = 0
    ) -> list[dict]:
        parts = parse_line_id(line_dict_id)
        j_id = next(
            (rid for _mk, mn, rid in parts if mn == "account.journal" and isinstance(rid, int)),
            None,
        )
        if not j_id:
            return []
        cg = options["column_groups"][0]
        cols = options["columns"]
        _t, _c, rows = report._fetch_aml_totals(
            [("journal_id", "=", j_id)], options, cg, "strict_range"
        )
        by_move = {}
        for r in rows:
            s = by_move.setdefault(
                r["move_id"],
                {"name": r["move_name"], "date": r["date"], "dr": 0.0, "cr": 0.0, "bal": 0.0},
            )
            s["dr"] += r["debit"]
            s["cr"] += r["credit"]
            s["bal"] += r["balance"]
        out = []
        for mid, info in by_move.items():
            out.append(
                {
                    "id": encode_line_id(
                        [(None, "account.journal", j_id), (None, "account.move", mid)]
                    ),
                    "name": f"{info['name']} ({format_date(self.env, info['date'])})",
                    "level": 2,
                    "parent_id": line_dict_id,
                    "model": "account.move",
                    "res_id": mid,
                    "caret_options": [
                        {
                            "label": self.env._("View Journal Entry"),
                            "action": "open_journal_entry",
                            "move_id": mid,
                        }
                    ],
                    "columns": [
                        report._make_cell(1, cols[0], options),
                        report._make_cell(0, cols[1], options),
                        report._make_cell(info["dr"], cols[2], options),
                        report._make_cell(info["cr"], cols[3], options),
                        report._make_cell(info["bal"], cols[4], options),
                    ],
                }
            )
        return out

    def _dynamic_lines_generator(self, report, options: dict) -> list[dict]:
        cg = options["column_groups"][0]
        cols = options["columns"]
        _t, _c, rows = report._fetch_aml_totals([], options, cg, "strict_range")
        if not rows:
            return []
        by_j = {}
        for r in rows:
            s = by_j.setdefault(r["journal_id"], {"moves": set(), "dr": 0.0, "cr": 0.0, "bal": 0.0})
            s["moves"].add(r["move_id"])
            s["dr"] += r["debit"]
            s["cr"] += r["credit"]
            s["bal"] += r["balance"]
        d_from, d_to = report._resolve_date_scope(cg["date"], "strict_range")
        journals = (
            self.env["account.journal"]
            .browse(list(by_j.keys()))
            .sorted(key=lambda j: (j.sequence, j.id))
        )
        unfolded = set(options.get("unfolded_lines") or [])
        unfold_all = bool(options.get("unfold_all"))
        lines = []
        for jrn in journals:
            info = by_j[jrn.id]
            moves = self.env["account.move"].browse(list(info["moves"]))
            to_rev = (
                len(moves.filtered(lambda m: m.state == "draft" or not m.checked))
                if "checked" in moves._fields
                else len(moves.filtered(lambda m: m.state == "draft"))
            )
            lid = encode_line_id([(None, "account.journal", jrn.id)])
            is_open = unfold_all or lid in unfolded
            dom = [
                ("journal_id", "=", jrn.id),
                ("date", ">=", str(d_from)),
                ("date", "<=", str(d_to)),
                ("company_id", "in", options["company_ids"]),
            ]
            lines.append(
                {
                    "id": lid,
                    "name": f"{jrn.name} ({jrn.code})",
                    "level": 1,
                    "unfoldable": True,
                    "unfolded": is_open,
                    "expand_function": "_expand_journal_lines",
                    "columns": [
                        report._make_cell(len(info["moves"]), cols[0], options),
                        report._make_cell(to_rev, cols[1], options),
                        report._make_cell(
                            info["dr"], cols[2], options, extra={"auditable": True, "domain": dom}
                        ),
                        report._make_cell(
                            info["cr"], cols[3], options, extra={"auditable": True, "domain": dom}
                        ),
                        report._make_cell(info["bal"], cols[4], options),
                    ],
                }
            )
            if is_open:
                lines.extend(self._expand_journal_lines(report, options, lid))
        return lines

    def _get_export_extra_sections(self, report, options: dict) -> list[dict]:
        cg = options["column_groups"][0]
        dom = report._base_aml_domain(options, cg, "strict_range")
        lines = self.env["account.move.line"].search(dom, order="date asc, id asc")
        if not lines:
            return []
        return [
            self._export_tax_summary(lines),
            self._export_grid_summary(lines),
            self._export_journal_entries_detail(lines),
        ]

    def _tax_for_non_deductible_line(self, ln):
        taxes = (
            ln.move_id.line_ids.filtered(
                lambda mvline: mvline.tax_ids
                and (mvline.deductible_percentage or 0.0) < 1.0
            ).mapped("tax_ids")
        )
        return taxes if len(taxes) == 1 else self.env["account.tax"]

    def _export_tax_summary(self, lines) -> dict:
        summary = {}
        for ln in lines:
            jn = ln.journal_id.name or ln.journal_id.code or ""
            for tax in ln.tax_ids:
                key = (jn, tax.name or "")
                slot = summary.setdefault(key, [0.0, 0.0, 0.0])
                slot[0] += ln.balance or 0.0
            if ln.tax_line_id:
                key = (jn, ln.tax_line_id.name or "")
                slot = summary.setdefault(key, [0.0, 0.0, 0.0])
                slot[1] += ln.balance or 0.0
            if ln.display_type == "non_deductible_tax":
                tax = self._tax_for_non_deductible_line(ln)
                key = (jn, tax.name if tax else self.env._("Non-Deductible"))
                slot = summary.setdefault(key, [0.0, 0.0, 0.0])
                slot[2] += ln.balance or 0.0
        rows = []
        for (jn, tn), (base, deductible, non_deductible) in sorted(summary.items()):
            gross_tax = deductible + non_deductible
            rows.append(
                [
                    jn,
                    tn,
                    base,
                    gross_tax,
                    non_deductible,
                    deductible,
                    gross_tax,
                ]
            )
        return {
            "title": self.env._("Tax Summary by Journal"),
            "headers": [
                self.env._("Journal"),
                self.env._("Tax"),
                self.env._("Base"),
                self.env._("Tax"),
                self.env._("Non-Deductible"),
                self.env._("Deductible"),
                self.env._("Tax Due"),
            ],
            "rows": rows,
        }

    def _export_grid_summary(self, lines) -> dict:
        grid = {}
        for ln in lines:
            jn = ln.journal_id.name or ln.journal_id.code or ""
            slot = grid.setdefault(
                jn,
                {"moves": set(), "debit": 0.0, "credit": 0.0, "balance": 0.0},
            )
            slot["moves"].add(ln.move_id.id)
            slot["debit"] += ln.debit or 0.0
            slot["credit"] += ln.credit or 0.0
            slot["balance"] += ln.balance or 0.0
        rows = []
        for jn, vals in sorted(grid.items()):
            moves = self.env["account.move"].browse(list(vals["moves"]))
            if "checked" in moves._fields:
                to_review = len(moves.filtered(lambda m: m.state == "draft" or not m.checked))
            else:
                to_review = len(moves.filtered(lambda m: m.state == "draft"))
            rows.append(
                [
                    jn,
                    len(moves),
                    to_review,
                    vals["debit"],
                    vals["credit"],
                    vals["debit"] - vals["credit"],
                    vals["balance"],
                ]
            )
        return {
            "title": self.env._("Grid Summary by Journal"),
            "headers": [
                self.env._("Journal"),
                self.env._("Documents"),
                self.env._("To Review"),
                self.env._("Debit"),
                self.env._("Credit"),
                self.env._("Signed"),
                self.env._("Balance"),
            ],
            "rows": rows,
        }

    def _export_journal_entries_detail(self, lines) -> dict:
        rows = []
        for ln in lines:
            acc = f"{ln.account_id.code or ''} {ln.account_id.name or ''}".strip()
            rows.append(
                [
                    ln.date,
                    ln.journal_id.name or ln.journal_id.code or "",
                    ln.move_id.name or "",
                    acc,
                    ln.name or "",
                    ln.debit or 0.0,
                    ln.credit or 0.0,
                    ln.balance or 0.0,
                ]
            )
        return {
            "title": self.env._("Journal Entries Detail"),
            "headers": [
                self.env._("Date"),
                self.env._("Journal"),
                self.env._("Entry"),
                self.env._("Account"),
                self.env._("Label"),
                self.env._("Debit"),
                self.env._("Credit"),
                self.env._("Balance"),
            ],
            "rows": rows,
        }


class PartnerLedgerHandler(models.AbstractModel):
    _name = "account.partner.ledger.report.handler"
    _inherit = ["account.report.custom.handler"]
    _description = "Partner Ledger Report Handler"
    _handles_growth_internally = True

    def _custom_options_initializer(self, report, options: dict, previous_options=None) -> None:
        options["show_currency_symbol"] = True
        options["highlight_negative"] = True
        options["search_bar"] = True
        options["column_headers"] = []
        options["columns"] = [
            {
                "name": self.env._("Journal"),
                "expression_label": "journal",
                "figure_type": "string",
                "shaded": False,
            },
            {
                "name": self.env._("Account"),
                "expression_label": "account",
                "figure_type": "string",
                "shaded": True,
            },
            {
                "name": self.env._("Date"),
                "expression_label": "date",
                "figure_type": "string",
                "shaded": False,
            },
            {
                "name": self.env._("Due Date"),
                "expression_label": "due_date",
                "figure_type": "string",
                "shaded": True,
            },
            {
                "name": self.env._("Matching"),
                "expression_label": "matching",
                "figure_type": "string",
                "shaded": False,
            },
            {
                "name": self.env._("Debit"),
                "expression_label": "debit",
                "figure_type": "monetary",
                "shaded": True,
            },
            {
                "name": self.env._("Credit"),
                "expression_label": "credit",
                "figure_type": "monetary",
                "shaded": False,
            },
            {
                "name": self.env._("Amount Currency"),
                "expression_label": "amount_currency",
                "figure_type": "string",
                "shaded": True,
            },
            {
                "name": self.env._("Balance"),
                "expression_label": "balance",
                "figure_type": "monetary",
                "shaded": False,
            },
        ]

    def _expand_partner_lines(
        self, report, options: dict, line_dict_id: str, progress=None, offset: int = 0
    ) -> list[dict]:
        parts = parse_line_id(line_dict_id)
        pid = next((rid for _mk, mn, rid in parts if mn == "res.partner"), 0)
        p_dom = _selected_partner_account_domain(options) + [
            ("partner_id", "=", pid if isinstance(pid, int) and pid else False)
        ]
        cg = options["column_groups"][0]
        cols = options["columns"]
        _ti, _ci, init_rows = report._fetch_aml_totals(p_dom, options, cg, "to_beginning_of_period")
        init_dr = sum(r["debit"] for r in init_rows)
        init_cr = sum(r["credit"] for r in init_rows)
        init_bal = sum(r["balance"] for r in init_rows)
        _t, _c, rows = report._fetch_aml_totals(p_dom, options, cg, "strict_range")
        main_curr = self.env["res.company"].browse(options["main_company_id"]).currency_id
        out = []
        running = init_bal
        if offset == 0 and (abs(init_dr) > 1e-9 or abs(init_cr) > 1e-9):
            out.append(
                {
                    "id": f"{line_dict_id}|init~~",
                    "name": self.env._("Initial Balance"),
                    "level": 3,
                    "parent_id": line_dict_id,
                    "columns": [report._make_cell("", cols[i], options) for i in range(5)]
                    + [
                        report._make_cell(init_dr, cols[5], options),
                        report._make_cell(init_cr, cols[6], options),
                        report._make_cell("", cols[7], options),
                        report._make_cell(init_bal, cols[8], options),
                    ],
                }
            )
        limit = int(options.get("load_more_limit") or 500)
        for r in rows[:offset]:
            running += r["balance"]
        for r in rows[offset : offset + limit]:
            running += r["balance"]
            cur_s = ""
            if r["currency_id"] and r["currency_id"] != main_curr.id:
                rc = self.env["res.currency"].browse(r["currency_id"])
                cur_s = f"{rc.symbol} {r['amount_currency']:,.{rc.decimal_places}f}"
            out.append(
                {
                    "id": encode_line_id(
                        [(None, "res.partner", pid or 0), (None, "account.move.line", r["id"])]
                    ),
                    "name": r["move_name"] or r["name"],
                    "level": 3,
                    "parent_id": line_dict_id,
                    "model": "account.move",
                    "res_id": r["move_id"],
                    "caret_options": [
                        {
                            "label": self.env._("View Journal Entry"),
                            "action": "open_journal_entry",
                            "move_id": r["move_id"],
                        }
                    ],
                    "columns": [
                        report._make_cell(r["journal_code"], cols[0], options),
                        report._make_cell(r["account_code"], cols[1], options),
                        report._make_cell(format_date(self.env, r["date"]), cols[2], options),
                        report._make_cell(
                            format_date(self.env, r["date_maturity"]) if r["date_maturity"] else "",
                            cols[3],
                            options,
                        ),
                        report._make_cell(r["matching_number"], cols[4], options),
                        report._make_cell(
                            r["debit"],
                            cols[5],
                            options,
                            extra={"auditable": True, "domain": [("id", "=", r["id"])]},
                        ),
                        report._make_cell(
                            r["credit"],
                            cols[6],
                            options,
                            extra={"auditable": True, "domain": [("id", "=", r["id"])]},
                        ),
                        report._make_cell(cur_s, cols[7], options),
                        report._make_cell(running, cols[8], options),
                    ],
                }
            )
        return out

    def _dynamic_lines_generator(self, report, options: dict) -> list[dict]:
        cg = options["column_groups"][0]
        cols = options["columns"]
        acc_dom = _selected_partner_account_domain(options)
        _ti, _ci, init_rows = report._fetch_aml_totals(
            acc_dom, options, cg, "to_beginning_of_period"
        )
        _tp, _cp, per_rows = report._fetch_aml_totals(acc_dom, options, cg, "strict_range")
        agg: dict[int, list[float]] = {}
        names: dict[int, str] = {}
        for r in init_rows + per_rows:
            pid = r["partner_id"] or 0
            names[pid] = r["partner_name"] or self.env._("Unknown Partner")
            s = agg.setdefault(pid, [0.0, 0.0, 0.0])
            s[0] += r["debit"]
            s[1] += r["credit"]
            s[2] += r["balance"]
        unfolded = set(options.get("unfolded_lines") or [])
        unfold_all = bool(options.get("unfold_all"))
        lines = []
        tdr = tcr = tbal = 0.0
        for pid in sorted(agg.keys(), key=lambda k: (k == 0, names[k].lower())):
            dr, cr, bal = agg[pid]
            tdr += dr
            tcr += cr
            tbal += bal
            lid = encode_line_id([(None, "res.partner", pid)])
            is_open = unfold_all or lid in unfolded
            dom = acc_dom + [
                ("partner_id", "=", pid or False),
                ("company_id", "in", options["company_ids"]),
            ]
            pills = []
            if pid:
                pills = [
                    {
                        "label": self.env._("Partner"),
                        "action": "open_record",
                        "model": "res.partner",
                        "res_id": pid,
                    },
                    {
                        "label": self.env._("Open Items"),
                        "action": "open_open_items",
                        "partner_id": pid,
                    },
                ]
            lines.append(
                {
                    "id": lid,
                    "name": names[pid],
                    "level": 1,
                    "unfoldable": True,
                    "unfolded": is_open,
                    "expand_function": "_expand_partner_lines",
                    "model": "res.partner" if pid else None,
                    "res_id": pid or None,
                    "annotatable": bool(pid),
                    "inline_pills": pills,
                    "columns": [report._make_cell("", cols[i], options) for i in range(5)]
                    + [
                        report._make_cell(
                            dr, cols[5], options, extra={"auditable": True, "domain": dom}
                        ),
                        report._make_cell(
                            cr, cols[6], options, extra={"auditable": True, "domain": dom}
                        ),
                        report._make_cell("", cols[7], options),
                        report._make_cell(
                            bal, cols[8], options, extra={"auditable": True, "domain": dom}
                        ),
                    ],
                }
            )
            if is_open:
                lines.extend(self._expand_partner_lines(report, options, lid))
        if lines:
            lines.append(
                {
                    "id": encode_line_id([("pl_total", None, None)]),
                    "name": self.env._("Total"),
                    "level": 0,
                    "is_total": True,
                    "columns": [report._make_cell("", cols[i], options) for i in range(5)]
                    + [
                        report._make_cell(tdr, cols[5], options),
                        report._make_cell(tcr, cols[6], options),
                        report._make_cell("", cols[7], options),
                        report._make_cell(tbal, cols[8], options),
                    ],
                }
            )
        return lines

    def action_open_send_wizard(self, report, options: dict, action_param=None) -> dict:
        pids = options.get("partner_ids") or []
        if not pids:
            acc_dom = _selected_partner_account_domain(options)
            _t, _c, rows = report._fetch_aml_totals(
                acc_dom, options, options["column_groups"][0], "from_beginning"
            )
            pids = sorted({r["partner_id"] for r in rows if r["partner_id"]})
        tpl = self.env.ref(
            "account_reports.email_template_customer_statement", raise_if_not_found=False
        )
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Send %s", report.name),
            "res_model": "account.report.send",
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "new",
            "context": {
                "default_account_report_id": report.id,
                "default_partner_ids": pids,
                "default_report_options": options,
                "default_mail_template_id": tpl.id if tpl else False,
            },
        }


class CustomerStatementHandler(models.AbstractModel):
    _name = "account.customer.statement.report.handler"
    _inherit = ["account.partner.ledger.report.handler"]
    _description = "Customer Statement Report Handler"

    def _custom_options_initializer(self, report, options: dict, previous_options=None) -> None:
        super()._custom_options_initializer(report, options, previous_options=previous_options)
        options["buttons"].append(
            {
                "name": self.env._("Send"),
                "sequence": 20,
                "action": "action_open_send_wizard",
                "primary": False,
            }
        )


class FollowupOpenItemsHandler(models.AbstractModel):
    _name = "account.followup.report.handler"
    _inherit = ["account.partner.ledger.report.handler"]
    _description = "Open Items Base Report Handler"

    def _custom_options_initializer(self, report, options: dict, previous_options=None) -> None:
        super()._custom_options_initializer(report, options, previous_options=previous_options)
        options["unreconciled"] = True
        options["buttons"].append(
            {
                "name": self.env._("Send"),
                "sequence": 20,
                "action": "action_open_send_wizard",
                "primary": False,
            }
        )


class AgedPartnerBalanceHandler(models.AbstractModel):
    _name = "account.aged.partner.balance.report.handler"
    _inherit = ["account.report.custom.handler"]
    _description = "Aged Partner Balance Base Handler"
    _handles_growth_internally = True
    _default_sign = 1.0

    def _custom_options_initializer(self, report, options: dict, previous_options=None) -> None:
        prev = previous_options or {}
        options["show_currency_symbol"] = True
        options["highlight_negative"] = True
        interval = max(1, min(365, int(prev.get("aging_interval") or 30)))
        based_on = (
            prev.get("aging_based_on")
            if prev.get("aging_based_on") in ("base_on_due_date", "base_on_invoice_date")
            else "base_on_due_date"
        )
        options["aging_interval"] = interval
        options["aging_based_on"] = based_on
        options["column_headers"] = []
        options["columns"] = [
            {
                "name": self.env._("Date"),
                "expression_label": "date",
                "figure_type": "string",
                "sortable": True,
                "shaded": False,
            },
            {
                "name": self.env._("At Date"),
                "expression_label": "period0",
                "figure_type": "monetary",
                "sortable": True,
                "shaded": True,
            },
            {
                "name": f"1-{interval}",
                "expression_label": "period1",
                "figure_type": "monetary",
                "sortable": True,
                "shaded": False,
            },
            {
                "name": f"{interval + 1}-{interval * 2}",
                "expression_label": "period2",
                "figure_type": "monetary",
                "sortable": True,
                "shaded": True,
            },
            {
                "name": f"{interval * 2 + 1}-{interval * 3}",
                "expression_label": "period3",
                "figure_type": "monetary",
                "sortable": True,
                "shaded": False,
            },
            {
                "name": f"{interval * 3 + 1}-{interval * 4}",
                "expression_label": "period4",
                "figure_type": "monetary",
                "sortable": True,
                "shaded": True,
            },
            {
                "name": self.env._("Older"),
                "expression_label": "period5",
                "figure_type": "monetary",
                "sortable": True,
                "shaded": False,
            },
            {
                "name": self.env._("Total"),
                "expression_label": "total",
                "figure_type": "monetary",
                "sortable": True,
                "shaded": True,
            },
        ]

    def _bucket_index(self, ref_date, as_of, interval: int) -> int:
        if not ref_date:
            return 0
        days = (as_of - ref_date).days
        if days <= 0:
            return 0
        for b in range(1, 5):
            if days <= interval * b:
                return b
        return 5

    def _compute_aged_rows(
        self, report, options: dict, partner_filter: int | None = None
    ) -> list[dict]:
        cg = options["column_groups"][0]
        as_of = fields.Date.to_date(cg["date"]["date_to"])
        interval = options["aging_interval"]
        use_inv_date = options["aging_based_on"] == "base_on_invoice_date"
        dom = _selected_partner_account_domain(options) + [("amount_residual", "!=", 0.0)]
        if partner_filter is not None:
            dom.append(("partner_id", "=", partner_filter or False))
        _t, _c, rows = report._fetch_aml_totals(dom, options, cg, "from_beginning")
        main_comp = self.env["res.company"].browse(options["main_company_id"])
        aged = []
        for r in rows:
            res = r["amount_residual"]
            if r["company_id"] != main_comp.id:
                src = self.env["res.company"].browse(r["company_id"])
                res = report._convert_amount(
                    res, src.currency_id, main_comp.currency_id, as_of, main_comp
                )
            if main_comp.currency_id.is_zero(res):
                continue
            ref_dt = r["invoice_date"] if use_inv_date else (r["date_maturity"] or r["date"])
            b_idx = self._bucket_index(ref_dt, as_of, interval)
            aged.append(
                {**r, "aged_date": ref_dt, "bucket": b_idx, "residual": res * self._default_sign}
            )
        return aged

    def _expand_aged_partner(
        self, report, options: dict, line_dict_id: str, progress=None, offset: int = 0
    ) -> list[dict]:
        parts = parse_line_id(line_dict_id)
        pid = next((rid for _mk, mn, rid in parts if mn == "res.partner"), 0)
        cols = options["columns"]
        rows = self._compute_aged_rows(
            report, options, partner_filter=pid if isinstance(pid, int) else 0
        )
        rows.sort(key=lambda r: (r["aged_date"] or r["date"], r["id"]), reverse=True)
        out = []
        for r in rows:
            vals = [0.0] * 6
            vals[r["bucket"]] = r["residual"]
            cells = [
                report._make_cell(
                    format_date(self.env, r["aged_date"]) if r["aged_date"] else "",
                    cols[0],
                    options,
                )
            ]
            for bi in range(6):
                cells.append(
                    report._make_cell(
                        vals[bi],
                        cols[bi + 1],
                        options,
                        extra={"auditable": vals[bi] != 0, "domain": [("id", "=", r["id"])]},
                    )
                )
            cells.append({"name": "", "no_format": None, "is_zero": True, "shaded": True})
            out.append(
                {
                    "id": encode_line_id(
                        [(None, "res.partner", pid), (None, "account.move.line", r["id"])]
                    ),
                    "name": r["move_name"] or r["name"],
                    "level": 3,
                    "parent_id": line_dict_id,
                    "model": "account.move",
                    "res_id": r["move_id"],
                    "caret_options": [
                        {
                            "label": self.env._("View Journal Entry"),
                            "action": "open_journal_entry",
                            "move_id": r["move_id"],
                        }
                    ],
                    "columns": cells,
                }
            )
        return out

    def _dynamic_lines_generator(self, report, options: dict) -> list[dict]:
        cols = options["columns"]
        rows = self._compute_aged_rows(report, options)
        by_partner: dict[int, dict] = {}
        for r in rows:
            pid = r["partner_id"] or 0
            slot = by_partner.setdefault(
                pid,
                {
                    "name": r["partner_name"] or self.env._("Unknown Partner"),
                    "buckets": [0.0] * 6,
                    "bucket_ids": [[] for _ in range(6)],
                    "all_ids": [],
                },
            )
            slot["buckets"][r["bucket"]] += r["residual"]
            slot["bucket_ids"][r["bucket"]].append(r["id"])
            slot["all_ids"].append(r["id"])
        unfolded = set(options.get("unfolded_lines") or [])
        unfold_all = bool(options.get("unfold_all"))
        entries = list(by_partner.items())
        order_col = options.get("order_column")
        if isinstance(order_col, dict) and order_col.get("expression_label"):
            lbl = order_col["expression_label"]
            desc = order_col.get("direction") == "DESC"
            if lbl == "total":
                entries.sort(key=lambda kv: sum(kv[1]["buckets"]), reverse=desc)
            elif lbl.startswith("period") and lbl[6:].isdigit():
                bi = int(lbl[6:])
                entries.sort(key=lambda kv: kv[1]["buckets"][bi], reverse=desc)
        else:
            entries.sort(key=lambda kv: (kv[0] == 0, kv[1]["name"].lower()))

        lines = [
            {
                "id": encode_line_id([("aged_root", None, None)]),
                "name": report.name,
                "level": 0,
                "is_total": False,
                "columns": [
                    {"name": "", "no_format": None, "is_zero": True, "shaded": c.get("shaded")}
                    for c in cols
                ],
            }
        ]
        gt = [0.0] * 6
        for pid, info in entries:
            lid = encode_line_id([(None, "res.partner", pid)])
            is_open = unfold_all or lid in unfolded
            rtot = sum(info["buckets"])
            cells = [report._make_cell("", cols[0], options)]
            for bi in range(6):
                gt[bi] += info["buckets"][bi]
                ids_b = info["bucket_ids"][bi]
                cells.append(
                    report._make_cell(
                        info["buckets"][bi],
                        cols[bi + 1],
                        options,
                        extra={
                            "auditable": bool(ids_b),
                            "domain": [("id", "in", ids_b or [-1])],
                            "name": f"{info['name']} ({cols[bi + 1]['name']})",
                        },
                    )
                )
            cells.append(
                report._make_cell(
                    rtot,
                    cols[7],
                    options,
                    extra={
                        "auditable": True,
                        "domain": [("id", "in", info["all_ids"])],
                        "name": info["name"],
                    },
                )
            )
            pills = (
                [
                    {
                        "label": self.env._("Partner"),
                        "action": "open_record",
                        "model": "res.partner",
                        "res_id": pid,
                    },
                    {
                        "label": self.env._("Open Items"),
                        "action": "open_open_items",
                        "partner_id": pid,
                    },
                ]
                if pid
                else []
            )
            lines.append(
                {
                    "id": lid,
                    "name": info["name"],
                    "level": 1,
                    "unfoldable": True,
                    "unfolded": is_open,
                    "expand_function": "_expand_aged_partner",
                    "model": "res.partner" if pid else None,
                    "res_id": pid or None,
                    "annotatable": bool(pid),
                    "inline_pills": pills,
                    "columns": cells,
                }
            )
            if is_open:
                lines.extend(self._expand_aged_partner(report, options, lid))
                if options.get("totals_below_sections"):
                    tcells = (
                        [report._make_cell("", cols[0], options)]
                        + [
                            report._make_cell(info["buckets"][bi], cols[bi + 1], options)
                            for bi in range(6)
                        ]
                        + [report._make_cell(rtot, cols[7], options)]
                    )
                    lines.append(
                        {
                            "id": f"{lid}|total~~",
                            "name": self.env._("Total %s", info["name"]),
                            "level": 1,
                            "is_total": True,
                            "parent_id": lid,
                            "columns": tcells,
                        }
                    )
        lines.append(
            {
                "id": encode_line_id([("aged_total", None, None)]),
                "name": self.env._("Total %s", report.name),
                "level": 0,
                "is_total": True,
                "columns": [report._make_cell("", cols[0], options)]
                + [report._make_cell(gt[bi], cols[bi + 1], options) for bi in range(6)]
                + [report._make_cell(sum(gt), cols[7], options)],
            }
        )
        return lines


class AgedReceivableHandler(models.AbstractModel):
    _name = "account.aged.receivable.report.handler"
    _inherit = ["account.aged.partner.balance.report.handler"]
    _description = "Aged Receivable Report Handler"
    _default_sign = 1.0


class AgedPayableHandler(models.AbstractModel):
    _name = "account.aged.payable.report.handler"
    _inherit = ["account.aged.partner.balance.report.handler"]
    _description = "Aged Payable Report Handler"
    _default_sign = -1.0
