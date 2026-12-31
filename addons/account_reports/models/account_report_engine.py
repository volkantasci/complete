# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import ast
import base64
import csv
import io
import itertools
import json
import re
from calendar import monthrange
from datetime import date, datetime, timedelta

import xlsxwriter
from odoo import Command, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools.misc import format_date
from PIL import Image

from .account_return import compute_return_period

ENGINE_VERSION = 1

ROUNDING_DIVISORS = {
    "decimals": (1.0, False, ".{sym}"),
    "units": (1.0, True, "{sym}"),
    "thousands": (1_000.0, False, "k{sym}"),
    "lakhs": (100_000.0, False, "L{sym}"),
    "millions": (1_000_000.0, False, "M{sym}"),
}

LAKH_CURRENCIES = {"INR", "PKR", "BDT", "NPR", "LKR"}

SUBFORMULA_COND_RE = re.compile(
    r"^(if_above|if_below)\(\s*(?:(?:LOW|HIGH)|CUR)\(\s*([+-]?\d+(?:\.\d+)?)\s*\)\s*\)$"
)
SUBFORMULA_BETWEEN_RE = re.compile(
    r"^if_between\(\s*(?:LOW|CUR)\(\s*([+-]?\d+(?:\.\d+)?)\s*\)\s*,\s*(?:HIGH|CUR)\(\s*([+-]?\d+(?:\.\d+)?)\s*\)\s*\)$"
)
SUBFORMULA_OTHER_RE = re.compile(
    r"^(if_other_expr_above|if_other_expr_below)\(\s*([A-Za-z0-9_]+\.[A-Za-z0-9_]+)\s*,\s*(?:(?:LOW|HIGH)|CUR)\(\s*([+-]?\d+(?:\.\d+)?)\s*\)\s*\)$"
)
SUBFORMULA_CROSS_RE = re.compile(r"^cross_report\(\s*([A-Za-z0-9_.]+)(?:\s*,\s*([a-z_]+))?\s*\)$")
SUBFORMULA_ROUND_RE = re.compile(r"rounding\s*=\s*(\d+)")
ACCT_PART_RE = re.compile(r"^([+-])?([A-Za-z0-9._]+?)?(?:\(([^()]+)\))?([DC])?$")
HTML_TAG_RE = re.compile(r"<[^>]+>")
IMAGE_MAGIC_PREFIXES = (b"\x89PNG", b"\xff\xd8\xff", b"GIF8", b"RIFF", b"<svg", b"<?xml")


def _build_company_logo_uri(company) -> str:
    raw_logo = company.logo if company else False
    if not raw_logo:
        return ""
    raw_bytes = raw_logo.encode("ascii") if isinstance(raw_logo, str) else bytes(raw_logo)
    try:
        payload = (
            raw_bytes
            if raw_bytes.lstrip().startswith(IMAGE_MAGIC_PREFIXES)
            else base64.b64decode(raw_bytes)
        )
    except ValueError:
        return ""
    if payload.lstrip().startswith((b"<svg", b"<?xml")):
        encoded_svg = base64.b64encode(payload).decode("ascii")
        return f"data:image/svg+xml;base64,{encoded_svg}"
    try:
        with Image.open(io.BytesIO(payload)) as picture:
            png_buf = io.BytesIO()
            picture.convert("RGBA").save(png_buf, format="PNG")
            encoded_png = base64.b64encode(png_buf.getvalue()).decode("ascii")
            return f"data:image/png;base64,{encoded_png}"
    except (OSError, ValueError):
        encoded_raw = base64.b64encode(payload).decode("ascii")
        return f"data:image/png;base64,{encoded_raw}"


def _shift_months(anchor: date, delta_months: int) -> date:
    total = (anchor.year * 12 + (anchor.month - 1)) + delta_months
    yr, mo = divmod(total, 12)
    mo += 1
    return date(yr, mo, min(anchor.day, monthrange(yr, mo)[1]))


def _month_bounds(anchor: date) -> tuple[date, date]:
    return date(anchor.year, anchor.month, 1), date(
        anchor.year, anchor.month, monthrange(anchor.year, anchor.month)[1]
    )


def _quarter_bounds(anchor: date) -> tuple[date, date]:
    q_start = ((anchor.month - 1) // 3) * 3 + 1
    q_end = q_start + 2
    return date(anchor.year, q_start, 1), date(
        anchor.year, q_end, monthrange(anchor.year, q_end)[1]
    )


def _format_period_caption(d_from: date, d_to: date, mode: str, flt: str, env) -> str:
    if mode == "single":
        return env._("As of %s", format_date(env, d_to))
    if (
        d_from.month == 1
        and d_from.day == 1
        and d_to.month == 12
        and d_to.day == 31
        and d_from.year == d_to.year
    ):
        return str(d_from.year)
    if (
        d_from.year == d_to.year
        and d_from.month == d_to.month
        and d_from.day == 1
        and d_to.day == monthrange(d_to.year, d_to.month)[1]
    ):
        return d_to.strftime("%b %Y")
    if d_from.year == d_to.year and (d_to.month - d_from.month) == 2 and d_from.day == 1:
        return f"Q{((d_from.month - 1) // 3) + 1} {d_from.year}"
    return f"{format_date(env, d_from)} - {format_date(env, d_to)}"


def encode_line_id(parts: list[tuple[str | None, str | None, int | str | None]]) -> str:
    tokens = []
    for markup, model_name, rec_id in parts:
        mk = str(markup or "")
        mn = str(model_name or "")
        ri = "" if rec_id in (None, False) else str(rec_id)
        tokens.append(f"{mk}~{mn}~{ri}")
    return "|".join(tokens)


def parse_line_id(line_dict_id: str) -> list[tuple[str, str, int | str | None]]:
    parsed = []
    for seg in (line_dict_id or "").split("|"):
        if not seg:
            continue
        bits = seg.split("~", 2)
        while len(bits) < 3:
            bits.append("")
        raw_id = bits[2]
        val: int | str | None = int(raw_id) if raw_id.isdigit() else (raw_id or None)
        parsed.append((bits[0], bits[1], val))
    return parsed


def _apply_domain_subformula(value: float, row_count: int, subformula: str) -> float:
    sub = (subformula or "sum").strip()
    if sub == "count_rows":
        return float(row_count)
    if sub == "-sum":
        return -value
    if sub == "sum_if_pos":
        return value if value > 0 else 0.0
    if sub == "sum_if_neg":
        return value if value < 0 else 0.0
    if sub == "-sum_if_pos":
        return -value if value > 0 else 0.0
    if sub == "-sum_if_neg":
        return -value if value < 0 else 0.0
    return value


def _split_top_level_terms(compact: str) -> list[str]:
    terms, depth, start = [], 0, 0
    for idx, ch in enumerate(compact):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif ch in "+-" and depth == 0 and idx > start:
            terms.append(compact[start:idx])
            start = idx
    if start < len(compact):
        terms.append(compact[start:])
    return terms


def _eval_safe_arithmetic(formula: str, namespace: dict, ndays: int) -> float:
    tree = ast.parse(formula.strip(), mode="eval")

    def _visit(node):
        if isinstance(node, ast.Expression):
            return _visit(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.Name):
            if node.id == "NDays":
                return float(ndays)
            return float(namespace.get(node.id, 0.0))
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            if node.value.id == "NDays":
                return float(ndays)
            key = f"{node.value.id}.{node.attr}"
            return float(namespace.get(key, 0.0))
        if isinstance(node, ast.UnaryOp):
            operand = _visit(node.operand)
            return -operand if isinstance(node.op, ast.USub) else operand
        if isinstance(node, ast.BinOp):
            lhs = _visit(node.left)
            rhs = _visit(node.right)
            if isinstance(node.op, ast.Add):
                return lhs + rhs
            if isinstance(node.op, ast.Sub):
                return lhs - rhs
            if isinstance(node.op, ast.Mult):
                return lhs * rhs
            if isinstance(node.op, ast.Div):
                return (lhs / rhs) if abs(rhs) > 1e-12 else 0.0
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            args = [_visit(a) for a in node.args]
            fname = node.func.id
            if fname == "min" and args:
                return min(args)
            if fname == "max" and args:
                return max(args)
            if fname == "abs" and args:
                return abs(args[0])
            if fname == "round" and args:
                return round(args[0], int(args[1])) if len(args) > 1 else round(args[0])
            if fname == "NDays":
                return float(ndays)
        return 0.0

    return float(_visit(tree))


def _parse_aggregation_subformula(subformula: str) -> dict:
    """Parse and fully validate an aggregation subformula."""
    sub = (subformula or "").strip()
    parsed = {"rounding": None, "cond": None, "between": None}
    if not sub:
        return parsed
    for raw_piece in re.split(r"[;,]", sub):
        piece = raw_piece.strip()
        if not piece:
            continue
        if rm := re.fullmatch(r"rounding\s*=\s*(\d+)", piece):
            parsed["rounding"] = int(rm.group(1))
        elif cm := SUBFORMULA_COND_RE.match(piece):
            parsed["cond"] = (cm.group(1), float(cm.group(2)))
        elif bm := SUBFORMULA_BETWEEN_RE.match(piece):
            parsed["between"] = (float(bm.group(1)), float(bm.group(2)))
        elif om := SUBFORMULA_OTHER_RE.match(piece):
            parsed["cond"] = (om.group(1), float(om.group(3)), om.group(2))
        else:
            raise ValueError(f"malformed subformula '{sub}'")
    return parsed


def _apply_aggregation_subformula(val: float, subformula: str, namespace: dict) -> float:
    sub = (subformula or "").strip()
    if not sub:
        return val
    if val is None:
        return None
    parsed = _parse_aggregation_subformula(sub)
    if parsed["between"]:
        low, high = parsed["between"]
        if val < low or val > high:
            val = 0.0
    cond = parsed["cond"]
    if cond:
        kind, bound = cond[0], cond[1]
        if len(cond) == 3:
            other_val = float(namespace.get(cond[2], 0.0))
            if kind == "if_other_expr_above" and other_val <= bound:
                val = 0.0
            elif kind == "if_other_expr_below" and other_val >= bound:
                val = 0.0
        elif kind == "if_above" and val <= bound:
            val = 0.0
        elif kind == "if_below" and val >= bound:
            val = 0.0
    if parsed["rounding"] is not None:
        val = round(float(val), parsed["rounding"])
    return val


def format_figure(
    value,
    figure_type: str,
    currency,
    rounding_unit: str = "decimals",
    negative_format: str = "minus_before",
    blank_if_zero: bool = False,
    show_symbol: bool = False,
) -> tuple[str, bool, bool]:
    """Return (formatted_text, is_zero, is_negative)."""
    if value is None:
        return "", False, False
    if figure_type in ("string", "text", "reference", "many2one", "datetime") or isinstance(
        value, str
    ):
        return str(value), False, False
    if figure_type == "date":
        return str(value), False, False
    if figure_type == "boolean":
        return ("Yes" if value else "No"), not bool(value), False
    num = float(value)
    if figure_type == "integer":
        iv = int(round(num))
        if iv == 0 and blank_if_zero:
            return "", True, False
        txt = f"({abs(iv):,})" if iv < 0 and negative_format == "parentheses" else f"{iv:,}"
        return txt, iv == 0, iv < 0
    if figure_type == "percentage":
        if abs(num) < 1e-6:
            return ("" if blank_if_zero else "0.0%"), True, False
        return f"{num:.1f}%", False, num < 0
    if figure_type == "float":
        if abs(num) < 1e-6:
            return ("" if blank_if_zero else "0.00"), True, False
        return f"{num:,.2f}", False, num < 0
    # monetary
    divisor, force_int, _tmpl = ROUNDING_DIVISORS.get(rounding_unit, (1.0, False, ".{sym}"))
    scaled = num / divisor
    digits = 0 if force_int else (currency.decimal_places if currency else 2)
    if rounding_unit in ("thousands", "lakhs", "millions"):
        digits = 2
    threshold = 0.5 * (10.0 ** (-digits)) if digits > 0 else 0.5
    if abs(scaled) < threshold:
        scaled = 0.0
    if scaled == 0.0:
        if blank_if_zero:
            return "", True, False
        base = f"{0.0:,.{digits}f}"
        if show_symbol and currency:
            base = (
                f"{currency.symbol} {base}"
                if currency.position == "before"
                else f"{base} {currency.symbol}"
            )
        return base, True, False
    is_neg = scaled < 0
    abs_txt = f"{abs(scaled):,.{digits}f}"
    if show_symbol and currency:
        core = (
            f"{currency.symbol} {abs_txt}"
            if currency.position == "before"
            else f"{abs_txt} {currency.symbol}"
        )
        if is_neg:
            if negative_format == "parentheses":
                return f"({core})", False, True
            if currency.position == "before":
                return f"{currency.symbol} -{abs_txt}", False, True
            return f"-{abs_txt} {currency.symbol}", False, True
        return core, False, False
    if is_neg:
        return (f"({abs_txt})" if negative_format == "parentheses" else f"-{abs_txt}"), False, True
    return abs_txt, False, False


class AccountReportLineDelta(models.Model):
    _inherit = "account.report.line"

    display_custom_groupby_warning = fields.Boolean(
        "Custom Group By Active", compute="_compute_display_custom_groupby_warning"
    )

    @api.depends("groupby", "user_groupby")
    def _compute_display_custom_groupby_warning(self) -> None:
        for ln in self:
            ln.display_custom_groupby_warning = bool(
                (ln.user_groupby or "").strip() != (ln.groupby or "").strip()
            )

    def action_reset_custom_groupby(self) -> bool:
        for ln in self:
            ln.user_groupby = ln.groupby
        return True


class AccountReportEngine(models.Model):
    _inherit = "account.report"

    display_custom_groupby_warning = fields.Boolean(
        "Custom Group By Active", compute="_compute_display_custom_groupby_warning"
    )
    horizontal_group_ids = fields.Many2many(
        "account.report.horizontal.group",
        "account_report_horizontal_group_rel",
        "report_id",
        "horizontal_group_id",
        "Horizontal Groups",
    )
    return_type_ids = fields.One2many("account.return.type", "report_id", "Return Types")
    snapshot_ids = fields.One2many("account.report.snapshot", "report_id", "Snapshots")
    custom_handler_model_id = fields.Many2one(
        "ir.model", "Custom Handler Model", ondelete="set null"
    )
    custom_handler_model_name = fields.Char(
        "Custom Handler", related="custom_handler_model_id.model", readonly=True
    )
    force_pdf_engine = fields.Selection(
        [("wkhtmltopdf", "wkhtmltopdf"), ("browserless", "Browserless")], "Force PDF Engine"
    )
    is_account_coverage_report_available = fields.Boolean(
        "Accounts Coverage Available", compute="_compute_is_account_coverage_report_available"
    )
    send_and_print_values = fields.Json("Queued Send Values")
    allow_account_audit_status_on_lines = fields.Boolean("Show Inline Audit Status")
    filter_analytic_groupby = fields.Boolean("Analytic Group By", default=False)
    is_basic_readable_report = fields.Boolean(
        "Basic Readable Report",
        compute="_compute_is_basic_readable_report",
        store=True,
    )

    @api.depends("name", "custom_handler_model_id.model")
    def _compute_is_basic_readable_report(self) -> None:
        allowed_names = {
            "Partner Ledger",
            "Customer Statement",
            "Aged Receivable",
            "Aged Payable",
            "Open Items",
            "Followup",
        }
        allowed_handlers = {
            "account.partner.ledger.report.handler",
            "account.customer.statement.report.handler",
            "account.followup.report.handler",
            "account.aged.receivable.report.handler",
            "account.aged.payable.report.handler",
        }
        for rep in self:
            rep.is_basic_readable_report = bool(
                rep.name in allowed_names or rep.custom_handler_model_name in allowed_handlers
            )

    @api.depends("groupby", "user_groupby")
    def _compute_display_custom_groupby_warning(self) -> None:
        for rep in self:
            rep.display_custom_groupby_warning = bool(
                (rep.user_groupby or "").strip() != (rep.groupby or "").strip()
            )

    @api.depends("root_report_id", "line_ids")
    def _compute_is_account_coverage_report_available(self) -> None:
        for rep in self:
            rep.is_account_coverage_report_available = bool(
                rep.line_ids
                and rep.custom_handler_model_name
                not in (
                    "account.general.ledger.report.handler",
                    "account.trial.balance.report.handler",
                    "account.journal.report.handler",
                    "account.partner.ledger.report.handler",
                    "account.aged.receivable.report.handler",
                    "account.aged.payable.report.handler",
                )
            )

    def _compute_report_option_filter(self, field_name, default_value=False):
        """Preserve standalone report flags when linked to an inactive composite report."""
        preserve = self.filtered(
            lambda r: (
                not r.section_main_report_ids
                and r.with_context(active_test=False).section_main_report_ids
            )
        )
        remaining = self - preserve
        if remaining:
            super(AccountReportEngine, remaining)._compute_report_option_filter(
                field_name, default_value=default_value
            )

    def write(self, vals):
        res = super().write(vals)
        if self.ids:
            self.env["account.report.snapshot"].sudo().search(
                [("report_id", "in", self.ids), ("invalidated", "=", False)]
            ).write({"invalidated": True})
        return res

    def _get_custom_handler(self):
        self.ensure_one()
        mname = self.custom_handler_model_name
        if mname and mname in self.env:
            return self.env[mname]
        parent = self.root_report_id
        if (
            parent
            and not self.line_ids
            and not self.section_report_ids
            and parent.custom_handler_model_name
            and parent.custom_handler_model_name in self.env
        ):
            return self.env[parent.custom_handler_model_name]
        return None

    def _check_report_read_access(self) -> None:
        user = self.env.user
        if user.has_group("account.group_account_readonly"):
            return
        if user.has_group("account.group_account_invoice") and self.custom_handler_model_name in (
            "account.customer.statement.report.handler",
            "account.followup.report.handler",
            "account.partner.ledger.report.handler",
        ):
            return
        if user.has_group("account.group_account_basic") and self.is_basic_readable_report:
            return
        raise AccessError(
            self.env._("You do not have permission to open accounting report '%s'.", self.name)
        )

    def _get_variants_for_company(self):
        self.ensure_one()
        root = self.root_report_id or self
        all_variants = root.variant_report_ids.sorted(key=lambda r: (r.sequence, r.id))
        comp = self.env.company
        eligible = self.env["account.report"]
        for var in all_variants:
            if var.availability_condition == "always":
                eligible |= var
            elif var.availability_condition == "country" and var.country_id == comp.country_id:
                eligible |= var
            elif var.availability_condition == "coa" and var.chart_template == comp.chart_template:
                eligible |= var
            elif var.availability_condition == "consolidation" and len(self.env.companies) > 1:
                eligible |= var
        return root, eligible

    @api.model
    def resolve_report_for_client(
        self, report_id=False, report_xmlid=False, no_reroute: bool = False
    ) -> dict:
        rep = self.browse(int(report_id)).exists() if report_id else self.env["account.report"]
        if not rep and report_xmlid:
            rep = self.env.ref(report_xmlid, raise_if_not_found=False) or self.env["account.report"]
        if not rep:
            rep = self.env.ref(
                "account_reports.balance_sheet", raise_if_not_found=False
            ) or self.search([], limit=1)
        if not rep:
            return {"report_id": False}
        rep._check_report_read_access()
        if not no_reroute and not rep.root_report_id:
            _root, eligible = rep._get_variants_for_company()
            preferred = eligible.filtered(
                lambda v: (
                    v.availability_condition in ("coa", "country")
                    and (v.line_ids or v.custom_handler_model_name or v.section_report_ids)
                )
            )[:1]
            if preferred:
                rep = preferred
        return {
            "report_id": rep.id,
            "name": rep.name,
            "company_ids": sorted(self.env.companies.ids),
        }

    # ------------------------------------------------------------------
    # Options initialization pipeline
    # ------------------------------------------------------------------

    def _compute_date_entry(
        self, flt: str, mode: str, prev_date: dict, period_offset: int = 0
    ) -> dict:
        comp = self.env.company
        today = fields.Date.context_today(self)
        fy = comp.compute_fiscalyear_dates(today)
        if flt in ("this_return_period", "previous_return_period"):
            per = comp.account_return_periodicity or "monthly"
            fallback_map = {
                "monthly": ("this_month", "previous_month"),
                "trimester": ("this_quarter", "previous_quarter"),
                "year": ("this_year", "previous_year"),
                "fiscalyear": ("this_year", "previous_year"),
            }
            fb = fallback_map.get(per)
            if fb:
                return self._compute_date_entry(
                    fb[1] if flt == "previous_return_period" else fb[0],
                    mode,
                    prev_date,
                    period_offset,
                )
        if flt == "custom":
            d_to = fields.Date.to_date(prev_date.get("date_to")) or today
            d_from = (
                fields.Date.to_date(prev_date.get("date_from"))
                or comp.compute_fiscalyear_dates(d_to)["date_from"]
            )
            if d_from > d_to:
                d_from = d_to
        elif flt == "today":
            d_to = today + timedelta(days=period_offset)
            d_from = comp.compute_fiscalyear_dates(d_to)["date_from"]
        elif flt in ("this_month", "previous_month"):
            shift = (-1 if flt == "previous_month" else 0) + period_offset
            anchor = _shift_months(date(today.year, today.month, 1), shift)
            d_from, d_to = _month_bounds(anchor)
        elif flt in ("this_quarter", "previous_quarter"):
            shift = (-3 if flt == "previous_quarter" else 0) + (period_offset * 3)
            anchor = _shift_months(date(today.year, today.month, 1), shift)
            d_from, d_to = _quarter_bounds(anchor)
        elif flt in ("this_year", "previous_year"):
            shift = (-12 if flt == "previous_year" else 0) + (period_offset * 12)
            anchor_end = _shift_months(fy["date_to"], shift)
            if self.use_fiscal_periods:
                shifted_fy = comp.compute_fiscalyear_dates(anchor_end)
                d_from, d_to = shifted_fy["date_from"], shifted_fy["date_to"]
            else:
                d_from, d_to = date(anchor_end.year, 1, 1), date(anchor_end.year, 12, 31)
        elif flt in ("this_return_period", "previous_return_period"):
            per = comp.account_return_periodicity or "monthly"
            cur_from, cur_to = compute_return_period(today, per, comp)
            step = (-1 if flt == "previous_return_period" else 0) + period_offset
            if step == 0:
                d_from, d_to = cur_from, cur_to
            else:
                months_map = {
                    "monthly": 1,
                    "2_months": 2,
                    "trimester": 3,
                    "4_months": 4,
                    "semester": 6,
                    "year": 12,
                    "fiscalyear": 12,
                }
                span = months_map.get(per, 1)
                d_from, d_to = compute_return_period(
                    _shift_months(cur_from, step * span), per, comp
                )
        else:
            d_from, d_to = _month_bounds(today)
        if mode == "single":
            d_from = comp.compute_fiscalyear_dates(d_to)["date_from"]
        return {
            "mode": mode,
            "filter": flt,
            "period": period_offset,
            "date_from": fields.Date.to_string(d_from),
            "date_to": fields.Date.to_string(d_to),
            "string": _format_period_caption(d_from, d_to, mode, flt, self.env),
        }

    def _init_options_dates(self, options: dict, prev: dict) -> None:
        mode = "range" if self.filter_date_range else "single"
        prev_date = prev.get("date") or {}
        default_flt = self.default_opening_date_filter or (
            "this_year" if mode == "range" else "today"
        )
        flt = prev_date.get("filter") or default_flt
        if flt in ("this_return_period", "previous_return_period") and (
            self.default_opening_date_filter
            not in ("this_return_period", "previous_return_period")
        ):
            flt = default_flt
        offset = int(prev_date.get("period") or 0)
        options["date"] = self._compute_date_entry(flt, mode, prev_date, offset)

    def _build_comparison_periods(self, base_date: dict, cmp_cfg: dict) -> list[dict]:
        flt = cmp_cfg.get("filter") or "no_comparison"
        count = max(1, min(12, int(cmp_cfg.get("number_period") or 1)))
        d_from = fields.Date.to_date(base_date["date_from"])
        d_to = fields.Date.to_date(base_date["date_to"])
        mode = base_date["mode"]
        periods = [dict(base_date)]
        if flt == "no_comparison":
            return periods
        if flt == "custom":
            c_to = fields.Date.to_date(cmp_cfg.get("date_to")) or _shift_months(d_to, -12)
            c_from = fields.Date.to_date(cmp_cfg.get("date_from")) or _shift_months(d_from, -12)
            periods.append(
                {
                    "mode": mode,
                    "filter": "custom",
                    "period": -1,
                    "date_from": fields.Date.to_string(c_from),
                    "date_to": fields.Date.to_string(c_to),
                    "string": _format_period_caption(c_from, c_to, mode, "custom", self.env),
                }
            )
            return periods
        span_days = (d_to - d_from).days + 1
        is_full_month = d_from.day == 1 and d_to.day == monthrange(d_to.year, d_to.month)[1]
        month_span = (d_to.year - d_from.year) * 12 + (d_to.month - d_from.month) + 1
        for step in range(1, count + 1):
            if flt == "same_last_year" or mode == "single":
                p_to = _shift_months(d_to, -12 * step)
                if (
                    mode == "single"
                    and base_date["filter"] in ("today", "this_year", "previous_year")
                    and flt == "previous_period"
                ):
                    fy_cur = self.env.company.compute_fiscalyear_dates(d_to)
                    p_to = _shift_months(fy_cur["date_from"] - timedelta(days=1), -12 * (step - 1))
                p_from = (
                    self.env.company.compute_fiscalyear_dates(p_to)["date_from"]
                    if mode == "single"
                    else _shift_months(d_from, -12 * step)
                )
            elif is_full_month:
                p_from = _shift_months(d_from, -month_span * step)
                p_end_m = _shift_months(date(d_to.year, d_to.month, 1), -month_span * step)
                p_to = date(p_end_m.year, p_end_m.month, monthrange(p_end_m.year, p_end_m.month)[1])
            else:
                p_to = d_from - timedelta(days=(step - 1) * span_days + 1)
                p_from = p_to - timedelta(days=span_days - 1)
            periods.append(
                {
                    "mode": mode,
                    "filter": flt,
                    "period": -step,
                    "date_from": fields.Date.to_string(p_from),
                    "date_to": fields.Date.to_string(p_to),
                    "string": _format_period_caption(p_from, p_to, mode, flt, self.env),
                }
            )
        if cmp_cfg.get("period_order") == "ascending":
            periods.reverse()
        return periods

    def _init_options_comparison(self, options: dict, prev: dict) -> None:
        pc = prev.get("comparison") or {}
        flt = pc.get("filter") or "no_comparison"
        num_p = max(1, min(12, int(pc.get("number_period") or 1)))
        order = (
            pc.get("period_order")
            if pc.get("period_order") in ("descending", "ascending")
            else "descending"
        )
        disp = (
            pc.get("display_mode")
            if pc.get("display_mode") in ("percentage", "amount")
            else "percentage"
        )
        cfg = {
            "filter": flt,
            "number_period": num_p,
            "date_from": pc.get("date_from") or options["date"]["date_from"],
            "date_to": pc.get("date_to") or options["date"]["date_to"],
            "period_order": order,
            "display_mode": disp,
            "periods": [],
            "string": self.env._("Comparison"),
        }
        if flt == "previous_period":
            cfg["string"] = (
                self.env._("Previous Period")
                if num_p == 1
                else self.env._("%s Previous Periods", num_p)
            )
        elif flt == "same_last_year":
            cfg["string"] = (
                self.env._("Previous Year")
                if num_p == 1
                else self.env._("%s Previous Years", num_p)
            )
        elif flt == "custom":
            cfg["string"] = f"{cfg['date_from']} - {cfg['date_to']}"
        cfg["periods"] = self._build_comparison_periods(options["date"], cfg)
        options["comparison"] = cfg
        options["filter_period_comparison"] = bool(self.filter_period_comparison)
        options["filter_growth_comparison"] = bool(self.filter_growth_comparison)
        options["filter_line_comparison"] = bool(self.filter_line_comparison)
        options["analytic_coverage_comparison"] = bool(
            prev.get("analytic_coverage_comparison")
            or pc.get("analytic_coverage_comparison")
        )
        options["line_comparison_id"] = prev.get("line_comparison_id") or False
        options["line_comparison_candidates"] = [
            {
                "id": encode_line_id([(None, "account.report.line", ln.id)]),
                "code": ln.code or "",
                "name": ln.name,
            }
            for ln in self.line_ids.sorted(key=lambda r: (r.sequence, r.id))
        ]
        if options["line_comparison_id"]:
            hit = next(
                (
                    c
                    for c in options["line_comparison_candidates"]
                    if c["id"] == options["line_comparison_id"]
                ),
                None,
            )
            if hit:
                cfg["string"] = f"% of {hit['name'][:18]}"

    def _init_options_journals(self, options: dict, prev: dict) -> None:
        options["filter_journals"] = bool(self.filter_journals)
        cids = options["company_ids"]
        journals = self.env["account.journal"].search(
            [("company_id", "in", cids)], order="company_id, sequence, id"
        )
        sel_ids = {int(x) for x in (prev.get("selected_journal_ids") or [])}
        j_list = []
        for jrn in journals:
            j_list.append(
                {
                    "id": jrn.id,
                    "name": jrn.name,
                    "code": jrn.code,
                    "type": jrn.type,
                    "company_id": jrn.company_id.id,
                    "company_name": jrn.company_id.name,
                    "selected": jrn.id in sel_ids,
                }
            )
        jg_model = self.env["account.journal.group"]
        jg_dom = (
            ["|", ("company_id", "=", False), ("company_id", "in", cids)]
            if "company_id" in jg_model._fields
            else []
        )
        groups = (
            jg_model.search(jg_dom, order="sequence, id")
            if jg_model.has_access("read")
            else jg_model
        )
        sel_grp = int(prev.get("selected_journal_group_id") or 0) or False
        options["journals"] = j_list
        # CE 20.0 ledgers (account.journal.group) list their journals through
        # journal_group_id; there is no exclusion list on the model.
        options["journal_groups"] = [
            {
                "id": g.id,
                "name": g.name,
                "included_journal_ids": g.included_journal_ids.ids,
            }
            for g in groups
        ]
        options["selected_journal_ids"] = list(sel_ids)
        options["selected_journal_group_id"] = sel_grp
        if sel_grp:
            grp = groups.filtered(lambda g: g.id == sel_grp)[:1]
            options["journals_label"] = grp.name if grp else self.env._("All Journals")
        elif sel_ids:
            picked = [j["code"] for j in j_list if j["selected"]]
            options["journals_label"] = ", ".join(picked[:3]) + ("..." if len(picked) > 3 else "")
        else:
            options["journals_label"] = self.env._("All Journals")

    def _init_options_account_type(self, options: dict, prev: dict) -> None:
        cfg = self.filter_account_type or "disabled"
        options["filter_account_type"] = cfg
        if cfg == "disabled":
            options["account_type"] = []
            return
        defaults = {
            "trade_receivable": cfg in ("both", "receivable"),
            "non_trade_receivable": cfg in ("both", "receivable"),
            "trade_payable": cfg in ("both", "payable"),
            "non_trade_payable": cfg in ("both", "payable"),
        }
        prev_map = {
            item["id"]: bool(item.get("selected"))
            for item in (prev.get("account_type") or [])
            if isinstance(item, dict)
        }
        labels = [
            ("trade_receivable", self.env._("Trade Receivable")),
            ("non_trade_receivable", self.env._("Non-Trade Receivable")),
            ("trade_payable", self.env._("Trade Payable")),
            ("non_trade_payable", self.env._("Non-Trade Payable")),
        ]
        options["account_type"] = [
            {"id": key, "name": lbl, "selected": prev_map.get(key, defaults[key])}
            for key, lbl in labels
        ]
        sel = {a["id"] for a in options["account_type"] if a["selected"]}
        if len(sel) in (0, 4):
            summary = self.env._("All")
        elif sel == {"trade_receivable", "non_trade_receivable"}:
            summary = self.env._("Receivable")
        elif sel == {"trade_payable", "non_trade_payable"}:
            summary = self.env._("Payable")
        elif sel == {"trade_receivable", "trade_payable"}:
            summary = self.env._("Trade Partners")
        elif sel == {"non_trade_receivable", "non_trade_payable"}:
            summary = self.env._("Non-Trade Partners")
        else:
            summary = ", ".join(a["name"] for a in options["account_type"] if a["selected"])
        options["account_type_label"] = self.env._("Account: %s", summary)

    def _init_options_partners(self, options: dict, prev: dict) -> None:
        options["filter_partner"] = bool(self.filter_partner)
        p_ids = [int(x) for x in (prev.get("partner_ids") or [])]
        c_ids = [int(x) for x in (prev.get("partner_categories") or [])]
        options["partner_ids"] = p_ids
        options["partner_categories"] = c_ids
        options["selected_partner_names"] = (
            self.env["res.partner"].browse(p_ids).exists().mapped("display_name") if p_ids else []
        )
        options["selected_category_names"] = (
            self.env["res.partner.category"].browse(c_ids).exists().mapped("name") if c_ids else []
        )
        options["available_partners"] = (
            [
                {"id": p.id, "name": p.display_name}
                for p in self.env["res.partner"].search([], order="name asc", limit=200)
            ]
            if self.filter_partner
            else []
        )
        options["available_partner_categories"] = (
            [
                {"id": c.id, "name": c.name}
                for c in self.env["res.partner.category"].search([], order="name asc", limit=100)
            ]
            if self.filter_partner
            else []
        )

    def _init_options_analytic(self, options: dict, prev: dict) -> None:
        enabled = self.env.user.has_group("analytic.group_analytic_accounting")
        options["filter_analytic"] = bool(
            enabled
            and (
                self.filter_analytic_groupby
                or self.root_report_id.filter_analytic_groupby
                or self.filter_period_comparison
            )
        )
        options["analytic_accounts"] = [int(x) for x in (prev.get("analytic_accounts") or [])]
        options["analytic_plans"] = [int(x) for x in (prev.get("analytic_plans") or [])]
        options["analytic_accounts_groupby"] = [
            int(x) for x in (prev.get("analytic_accounts_groupby") or [])
        ]
        options["analytic_plans_groupby"] = [
            int(x) for x in (prev.get("analytic_plans_groupby") or [])
        ]
        options["analytic_simulations"] = bool(
            prev.get("analytic_simulations", False)
            and self.env.user.has_group("account.group_account_readonly")
        )
        if options["filter_analytic"]:
            accs = self.env["account.analytic.account"].search(
                ["|", ("company_id", "=", False), ("company_id", "in", options["company_ids"])],
                order="name asc",
                limit=100,
            )
            plans = self.env["account.analytic.plan"].search([], order="name asc", limit=50)
            options["available_analytic_accounts"] = [
                {"id": a.id, "name": a.display_name} for a in accs
            ]
            options["available_analytic_plans"] = [{"id": p.id, "name": p.name} for p in plans]
        else:
            options["available_analytic_accounts"] = []
            options["available_analytic_plans"] = []

    def _init_options_horizontal_groups(self, options: dict, prev: dict) -> None:
        hg_env = self.env["account.report.horizontal.group"]
        grps = (
            self.horizontal_group_ids or self.root_report_id.horizontal_group_ids
            if hg_env.has_access("read")
            else hg_env
        )
        options["available_horizontal_groups"] = [{"id": g.id, "name": g.name} for g in grps]
        raw_hg = prev.get("selected_horizontal_group_id")
        sel_id = int(raw_hg) if raw_hg and int(raw_hg) in grps.ids else False
        options["selected_horizontal_group_id"] = sel_id
        grp = grps.filtered(lambda g: g.id == sel_id)[:1] if sel_id else hg_env
        options["selected_horizontal_group_name"] = grp.name if grp else self.env._("None")

    def _init_options_budgets(self, options: dict, prev: dict) -> None:
        bud_env = self.env["account.report.budget"]
        can_read_budgets = bud_env.has_access("read")
        enabled_bud = bool(
            can_read_budgets and (self.filter_budgets or self.root_report_id.filter_budgets)
        )
        options["filter_budgets"] = enabled_bud
        if not enabled_bud:
            options["budgets"] = []
            options["selected_budget_ids"] = []
            options["budget_show_all_accounts"] = False
            return
        budgets = bud_env.search([("company_id", "in", options["company_ids"])])
        sel = [int(x) for x in (prev.get("selected_budget_ids") or []) if int(x) in budgets.ids]
        options["budgets"] = [
            {"id": b.id, "name": b.name, "selected": b.id in sel} for b in budgets
        ]
        options["selected_budget_ids"] = sel
        options["budget_show_all_accounts"] = bool(prev.get("budget_show_all_accounts", False))

    def _init_options_variants_and_tax_units(self, options: dict, prev: dict) -> None:
        root, eligible = self._get_variants_for_company()
        choices = root | eligible
        options["available_variants"] = [{"id": r.id, "name": r.name} for r in choices]
        options["selected_variant_id"] = self.id
        options["selected_variant_name"] = self.name
        inactive_count = self.with_context(active_test=False).search_count(
            [("root_report_id", "=", root.id), ("active_fallback", "=", False)]
        )
        options["has_inactive_variants"] = bool(inactive_count)
        tu_env = self.env["account.tax.unit"]
        units = (
            tu_env.search([("company_ids", "in", options["company_ids"])])
            if self.filter_multi_company == "tax_units" and tu_env.has_access("read")
            else tu_env
        )
        options["available_tax_units"] = (
            [
                {
                    "id": u.id,
                    "name": u.name,
                    "vat": u.vat,
                    "main_company_id": u.main_company_id.id,
                    "company_ids": u.company_ids.ids,
                }
                for u in units
            ]
            if self.filter_multi_company == "tax_units" and units
            else []
        )
        raw_tu = prev.get("tax_unit")
        if raw_tu and raw_tu != "company_only" and int(raw_tu) in units.ids:
            tu = units.filtered(lambda u: u.id == int(raw_tu))[:1]
            options["tax_unit"] = tu.id
            options["tax_unit_label"] = self.env._("Tax Unit: %s", tu.name)
            options["tax_unit_vat"] = tu.vat
            options["company_ids"] = tu.company_ids.ids
        else:
            options["tax_unit"] = "company_only"
            options["tax_unit_label"] = self.env._("Tax Unit: Company Only")
            options["tax_unit_vat"] = self.env.company.vat or ""

    def _init_options_extra(self, options: dict, prev: dict) -> None:
        can_draft = self.env.user.has_group("account.group_account_readonly")
        options["filter_show_draft"] = bool(self.filter_show_draft and can_draft)
        options["all_entries"] = bool(
            prev.get("all_entries", False) and options["filter_show_draft"]
        )
        options["filter_unreconciled"] = bool(self.filter_unreconciled)
        options["unreconciled"] = bool(
            prev.get("unreconciled", False) and options["filter_unreconciled"]
        )
        options["filter_unfold_all"] = bool(self.filter_unfold_all)
        options["unfold_all"] = bool(prev.get("unfold_all", False))
        options["unfolded_lines"] = list(prev.get("unfolded_lines") or [])
        options["filter_hierarchy"] = self.filter_hierarchy or "never"
        if "hierarchy" in prev:
            options["hierarchy"] = bool(
                prev.get("hierarchy") and self.filter_hierarchy in ("by_default", "optional")
            )
        else:
            options["hierarchy"] = bool(self.filter_hierarchy == "by_default")
        options["filter_hide_0_lines"] = self.filter_hide_0_lines or "optional"
        options["hide_0_lines"] = (
            "always"
            if prev.get("hide_0_lines") in (True, "always")
            or (prev.get("hide_0_lines") is None and self.filter_hide_0_lines == "by_default")
            else "never"
        )
        has_split = any(ln.horizontal_split_side == "right" for ln in self.line_ids)
        options["allow_horizontal_split"] = bool(has_split)
        options["split_horizontally"] = bool(prev.get("split_horizontally", False) and has_split)
        options["integer_rounding_enabled"] = bool(prev.get("integer_rounding_enabled", False))
        self._init_options_filters(options, prev)
        options["consolidation"] = bool(prev.get("consolidation", len(options["company_ids"]) > 1))
        options["multi_company_names"] = (
            self.env["res.company"].browse(options["company_ids"]).mapped("name")
        )
        options["totals_below_sections"] = bool(self.env.company.totals_below_sections)
        options["negative_format"] = (
            self.env.company.account_reports_negative_format or "minus_before"
        )
        options["currency_translation"] = self.currency_translation or "cta"
        options["filter_aml_ir_filters"] = bool(self.filter_aml_ir_filters)
        options["ir_filters"] = (
            [
                {
                    "id": f.id,
                    "name": f.name,
                    "domain": f.domain,
                    "selected": f.id in (prev.get("selected_ir_filter_ids") or []),
                }
                for f in self.env["ir.filters"].search([("model_id", "=", "account.move.line")])
            ]
            if self.filter_aml_ir_filters
            else []
        )
        options["selected_ir_filter_ids"] = [
            f["id"] for f in options["ir_filters"] if f["selected"]
        ]
        curr = self.env.company.currency_id
        sym = curr.symbol if curr else "$"
        ru = prev.get("rounding_unit") or (
            "units" if options["integer_rounding_enabled"] else "decimals"
        )
        if ru not in ROUNDING_DIVISORS:
            ru = "decimals"
        options["rounding_unit"] = ru
        unit_choices = []
        for code, (_div, _fi, tmpl) in ROUNDING_DIVISORS.items():
            if code == "lakhs" and (not curr or curr.name not in LAKH_CURRENCIES):
                continue
            unit_choices.append({"id": code, "name": self.env._("In %s", tmpl.format(sym=sym))})
        options["rounding_unit_names"] = unit_choices
        options["rounding_unit_label"] = next(
            (u["name"] for u in unit_choices if u["id"] == ru), f"In .{sym}"
        )
        options["filter_search_bar"] = (prev.get("filter_search_bar") or "").strip()
        options["search_bar"] = bool(self.search_bar)
        options["order_column"] = prev.get("order_column") or False
        options["dismissed_warnings"] = list(prev.get("dismissed_warnings") or [])
        options["return_id"] = prev.get("return_id") or self.env.context.get("return_id") or False

    def _compute_extra_options_summary(self, options: dict) -> str:
        parts = [
            self.env._("With Draft Entries")
            if options.get("all_entries")
            else self.env._("Posted Entries")
        ]
        if options.get("filter_cash_basis"):
            parts.append(
                self.env._("Cash Basis")
                if options.get("cash_basis")
                else self.env._("Accrual Basis")
            )
        if options.get("unreconciled"):
            parts.append(self.env._("Unreconciled Entries"))
        if options.get("analytic_simulations"):
            parts.append(self.env._("Including Analytic Simulations"))
        return ", ".join(parts)

    def _init_options_buttons(self, options: dict) -> None:
        options["buttons"] = [
            {
                "name": self.env._("Print"),
                "sequence": 10,
                "action": "export_file",
                "action_param": "export_to_pdf",
                "primary": True,
            }
        ]
        cog = [
            {
                "name": self.env._("XLSX"),
                "sequence": 20,
                "action": "export_file",
                "action_param": "export_to_xlsx",
            }
        ]
        if self.is_account_coverage_report_available:
            cog.append(
                {
                    "name": self.env._("Accounts Coverage Report"),
                    "sequence": 60,
                    "action": "export_file",
                    "action_param": "export_accounts_coverage_xlsx",
                }
            )
        options["cog_buttons"] = cog

    def _build_column_groups(
        self, options: dict
    ) -> tuple[list[dict], list[list[dict]], list[dict]]:
        base_cols = [
            {
                "name": col.name,
                "expression_label": col.expression_label,
                "figure_type": col.figure_type,
                "sortable": bool(col.sortable),
                "blank_if_zero": bool(col.blank_if_zero),
                "custom_audit_action_id": col.custom_audit_action_id.id or False,
            }
            for col in self.column_ids.sorted(key=lambda c: (c.sequence, c.id))
        ] or [
            {
                "name": self.env._("Balance"),
                "expression_label": "balance",
                "figure_type": "monetary",
                "sortable": False,
                "blank_if_zero": False,
                "custom_audit_action_id": False,
            }
        ]

        periods = options["comparison"]["periods"]
        # Horizontal group slices
        hg_slices = [{"label": None, "domain": [], "is_total": False, "key": ""}]
        hg_id = options.get("selected_horizontal_group_id")
        hg_empty = False
        if hg_id:
            grp = self.env["account.report.horizontal.group"].browse(int(hg_id)).exists()
            if grp:
                levels = grp._get_header_levels_data()
                combos = (
                    list(
                        itertools.product(*[[(fn, r) for r in recs] for fn, recs in levels if recs])
                    )
                    if levels and any(recs for _fn, recs in levels)
                    else []
                )
                if combos:
                    hg_slices = []
                    for combo in combos:
                        dom = []
                        lbls = []
                        keys = []
                        for fn, rec in combo:
                            if fn == "journal_group_id":
                                # A ledger slice holds the journals of that ledger only.
                                dom.append(("journal_id.journal_group_id", "=", rec.id))
                            else:
                                dom.append((fn, "=", rec.id))
                            lbls.append(rec.display_name)
                            keys.append(f"{fn}:{rec.id}")
                        hg_slices.append(
                            {
                                "label": " / ".join(lbls),
                                "domain": dom,
                                "is_total": False,
                                "key": ",".join(keys),
                            }
                        )
                    hg_slices.append(
                        {
                            "label": self.env._("Total"),
                            "domain": [],
                            "is_total": True,
                            "key": "hg_total",
                        }
                    )
                else:
                    hg_slices = []
                    hg_empty = True
        if hg_empty:
            options["has_growth_column"] = False
            return [], [], []

        # Analytic groupby slices
        an_slices = [{"label": None, "analytic_account_id": False, "key": ""}]
        an_acc_ids = options.get("analytic_accounts_groupby") or []
        an_plan_ids = options.get("analytic_plans_groupby") or []
        if an_acc_ids or an_plan_ids:
            dom = []
            if an_acc_ids and an_plan_ids:
                dom = ["|", ("id", "in", an_acc_ids), ("plan_id", "in", an_plan_ids)]
            elif an_acc_ids:
                dom = [("id", "in", an_acc_ids)]
            else:
                dom = [("plan_id", "in", an_plan_ids)]
            an_recs = self.env["account.analytic.account"].search(dom, order="name asc")
            if an_recs:
                an_slices = [
                    {"label": a.display_name, "analytic_account_id": a.id, "key": f"an:{a.id}"}
                    for a in an_recs
                ]

        groups = []
        top_headers = []
        leaf_cols = []
        show_period_row = (
            len(periods) > 1
            or bool(options.get("selected_budget_ids"))
            or hg_id
            or len(an_slices) > 1
        )
        for p_idx, period in enumerate(periods):
            for _h_idx, hg in enumerate(hg_slices):
                for an in an_slices:
                    gkey = f"p{p_idx}|{hg['key']}|{an['key']}"
                    g_opts = {
                        "key": gkey,
                        "date": period,
                        "forced_domain": list(hg["domain"]),
                        "is_hg_total": hg["is_total"],
                        "hg_label": hg["label"],
                        "analytic_account_id": an["analytic_account_id"],
                        "period_index": p_idx,
                        "is_budget": False,
                        "budget_id": False,
                    }
                    groups.append(g_opts)
                    if hg["label"]:
                        hdr_name = (
                            f"{hg['label']} ({period['string']})"
                            if len(periods) > 1
                            else hg["label"]
                        )
                    elif an["label"]:
                        hdr_name = (
                            f"{an['label']} ({period['string']})"
                            if len(periods) > 1
                            else an["label"]
                        )
                    elif options.get("selected_budget_ids"):
                        hdr_name = (
                            self.env._("Period Total") if len(periods) == 1 else period["string"]
                        )
                    else:
                        hdr_name = period["string"]
                    if show_period_row:
                        top_headers.append(
                            {
                                "name": hdr_name,
                                "colspan": len(base_cols),
                                "shaded": (len(groups) % 2 == 0),
                            }
                        )
                    for c in base_cols:
                        leaf_cols.append(
                            {
                                **c,
                                "column_group_key": gkey,
                                "shaded": (len(groups) % 2 == 0),
                                "is_comparison": False,
                                "is_budget": False,
                            }
                        )

        # Selected financial budgets
        for b_id in options.get("selected_budget_ids") or []:
            bud = self.env["account.report.budget"].browse(b_id).exists()
            if not bud:
                continue
            bkey = f"budget:{bud.id}"
            groups.append(
                {
                    "key": bkey,
                    "date": options["date"],
                    "forced_domain": [],
                    "is_hg_total": False,
                    "analytic_account_id": False,
                    "period_index": 0,
                    "is_budget": True,
                    "budget_id": bud.id,
                    "budget_name": bud.name,
                }
            )
            top_headers.append({"name": bud.name, "colspan": 1, "shaded": True})
            leaf_cols.append(
                {
                    "name": "",
                    "expression_label": "balance",
                    "figure_type": "monetary",
                    "column_group_key": bkey,
                    "shaded": True,
                    "is_comparison": False,
                    "is_budget": True,
                    "budget_id": bud.id,
                }
            )
            top_headers.append({"name": "%", "colspan": 1, "shaded": False})
            leaf_cols.append(
                {
                    "name": "",
                    "expression_label": "_budget_pct",
                    "figure_type": "percentage",
                    "column_group_key": f"budget_pct:{bud.id}",
                    "shaded": False,
                    "is_comparison": True,
                    "is_budget_pct": True,
                    "budget_id": bud.id,
                }
            )

        # Growth comparison column when exactly 2 comparable period groups and no horizontal split
        options["has_growth_column"] = False
        if (
            options.get("filter_growth_comparison")
            and len(periods) == 2
            and not hg_id
            and len(an_slices) == 1
            and not options.get("selected_budget_ids")
            and len(base_cols) == 1
        ):
            options["has_growth_column"] = True
            disp_mode = options["comparison"].get("display_mode", "percentage")
            sym = self.env.company.currency_id.symbol or "$"
            hdr_lbl = (
                self.env._("Change (%)")
                if disp_mode == "percentage"
                else self.env._("Change (%s)", sym)
            )
            top_headers.append({"name": hdr_lbl, "colspan": 1, "shaded": False, "is_growth": True})
            leaf_cols.append(
                {
                    "name": "",
                    "expression_label": "_growth",
                    "figure_type": "percentage" if disp_mode == "percentage" else "monetary",
                    "column_group_key": "_growth",
                    "shaded": False,
                    "is_comparison": True,
                    "is_growth": True,
                }
            )

        # Common-size Line Comparison ("Percentage of <line>")
        if options.get("line_comparison_id") and len(base_cols) == 1:
            top_headers = top_headers or [
                {"name": options["date"]["string"], "colspan": 1, "shaded": False}
            ]
            top_headers.append({"name": "%", "colspan": 1, "shaded": True})
            leaf_cols.append(
                {
                    "name": "",
                    "expression_label": "_line_pct",
                    "figure_type": "percentage",
                    "column_group_key": "_line_pct",
                    "shaded": True,
                    "is_comparison": True,
                    "is_line_pct": True,
                }
            )

        header_rows = [top_headers] if top_headers else []
        return groups, header_rows, leaf_cols

    def get_options(self, previous_options=None) -> dict:
        self.ensure_one()
        prev = previous_options or {}
        cids = list(self.env.companies.ids)
        options = {
            "report_id": self.id,
            "report_name": self.name,
            "company_ids": cids,
            "main_company_id": self.env.company.id,
            "currency_symbol": self.env.company.currency_id.symbol or "$",
            "allow_audit_status": bool(self.allow_account_audit_status_on_lines),
            "can_edit": self.env.user.has_group("account.group_account_user"),
            "is_manager": self.env.user.has_group("account.group_account_manager"),
            "export_mode": prev.get("export_mode") or False,
            "load_more_limit": self.load_more_limit or 500,
        }
        self._init_options_dates(options, prev)
        self._init_options_comparison(options, prev)
        self._init_options_variants_and_tax_units(options, prev)
        self._init_options_journals(options, prev)
        self._init_options_account_type(options, prev)
        self._init_options_partners(options, prev)
        self._init_options_analytic(options, prev)
        self._init_options_horizontal_groups(options, prev)
        self._init_options_budgets(options, prev)
        self._init_options_extra(options, prev)
        self._init_options_buttons(options)
        groups, header_rows, leaf_cols = self._build_column_groups(options)
        options["column_groups"] = groups
        options["column_headers"] = header_rows
        options["columns"] = leaf_cols
        handler = self._get_custom_handler()
        if handler is not None and hasattr(handler, "_custom_options_initializer"):
            handler._custom_options_initializer(self, options, previous_options=prev)
        options["extra_options_label"] = self._compute_extra_options_summary(options)
        return options

    def _init_options_filters(self, options: dict, prev: dict) -> None:
        """Canonical hook for filter flags; cash-basis extension overrides it."""
        options["filter_cash_basis"] = False
        options["cash_basis"] = False

    # ------------------------------------------------------------------
    # Date scopes, query context, currency conversion & 8 engines
    # ------------------------------------------------------------------

    def _resolve_date_scope(self, date_cfg: dict, date_scope: str) -> tuple[date | None, date]:
        d_from = fields.Date.to_date(date_cfg["date_from"])
        d_to = fields.Date.to_date(date_cfg["date_to"])
        comp = self.env.company
        fy = comp.compute_fiscalyear_dates(d_to)
        if date_scope == "from_beginning":
            return None, d_to
        if date_scope == "from_fiscalyear":
            return fy["date_from"], d_to
        if date_scope == "to_beginning_of_fiscalyear":
            return None, fy["date_from"] - timedelta(days=1)
        if date_scope == "to_beginning_of_period":
            return None, d_from - timedelta(days=1)
        if date_scope == "previous_return_period":
            per = comp.account_return_periodicity or "monthly"
            span = {
                "monthly": 1,
                "2_months": 2,
                "trimester": 3,
                "4_months": 4,
                "semester": 6,
                "year": 12,
                "fiscalyear": 12,
            }.get(per, 1)
            return compute_return_period(_shift_months(d_from, -span), per, comp)
        return d_from, d_to

    def _base_aml_domain(
        self, options: dict, col_group: dict, date_scope: str = "strict_range"
    ) -> list:
        d_from, d_to = self._resolve_date_scope(col_group["date"], date_scope)
        dom = [
            ("company_id", "in", options["company_ids"]),
            ("display_type", "not in", ("line_section", "line_subsection", "line_note")),
        ]
        dom.append(
            ("parent_state", "in", ("posted", "draft"))
            if options.get("all_entries")
            else ("parent_state", "=", "posted")
        )
        if d_from:
            dom.append(("date", ">=", d_from))
        if d_to:
            dom.append(("date", "<=", d_to))
        if options.get("selected_journal_ids"):
            dom.append(("journal_id", "in", options["selected_journal_ids"]))
        elif options.get("selected_journal_group_id"):
            grp = (
                self.env["account.journal.group"]
                .browse(options["selected_journal_group_id"])
                .exists()
            )
            if grp:
                # CE 20.0 ledger filter: keep the journals assigned to the ledger.
                dom.append(("journal_id.journal_group_id", "=", grp.id))
        if options.get("partner_ids"):
            dom.append(("partner_id", "in", options["partner_ids"]))
        if options.get("partner_categories"):
            dom.append(("partner_id.category_id", "in", options["partner_categories"]))
        if options.get("unreconciled"):
            recon_limit = d_to or fields.Date.context_today(self)
            dom.append(("id", "in", self._unreconciled_candidate_ids(options, recon_limit)))
        for flt in options.get("ir_filters") or []:
            if flt.get("selected") and flt.get("domain"):
                try:
                    extra = ast.literal_eval(flt["domain"])
                    if isinstance(extra, list):
                        dom.extend(extra)
                except (ValueError, SyntaxError):
                    pass
        if col_group.get("forced_domain"):
            dom.extend(col_group["forced_domain"])
        return dom

    def _unreconciled_candidate_ids(self, options: dict, recon_limit) -> list[int]:
        cids = list(options.get("company_ids") or self.env.companies.ids)
        if not cids:
            return []
        self.env.cr.execute(
            """
            SELECT aml.id
              FROM account_move_line aml
             WHERE aml.company_id IN %s
               AND (
                     aml.reconciled IS NOT TRUE
                  OR EXISTS (
                        SELECT 1
                          FROM account_partial_reconcile apr
                         WHERE (apr.debit_move_id = aml.id OR apr.credit_move_id = aml.id)
                           AND apr.max_date > %s
                     )
                  OR EXISTS (
                        SELECT 1
                          FROM account_partial_reconcile apr2
                          JOIN account_move_line peer
                            ON peer.id IN (apr2.debit_move_id, apr2.credit_move_id)
                         WHERE apr2.full_reconcile_id = aml.full_reconcile_id
                           AND peer.id != aml.id
                           AND peer.date > %s
                     )
               )
            """,
            (tuple(cids), recon_limit, recon_limit),
        )
        ids = [row[0] for row in self.env.cr.fetchall()]
        return ids or [-1]

    def _prepare_query_context(self, options: dict) -> dict:
        """Hook extended by account_reports_cash_basis to prepare temp tables."""
        return dict(self.env.context)

    def _get_cash_basis_audit_domain(self, options: dict) -> list:
        """Hook extended by account_reports_cash_basis for audit drill-down."""
        return []

    def _convert_amount(
        self, amount: float, src_currency, dst_currency, conv_date: date, company
    ) -> float:
        if not amount or not src_currency or src_currency == dst_currency:
            return amount
        return src_currency._convert(
            amount, dst_currency, company, conv_date or fields.Date.context_today(self)
        )

    def _fetch_aml_totals(
        self, domain: list, options: dict, col_group: dict, date_scope: str = "strict_range"
    ) -> tuple[float, int, list[dict]]:
        """Query move lines honoring cash-basis hooks, analytics, and multi-company rates."""
        ctx = self._prepare_query_context(options)
        full_dom = self._base_aml_domain(options, col_group, date_scope) + list(domain or [])
        d_from, d_to = self._resolve_date_scope(col_group["date"], date_scope)
        main_comp = self.env["res.company"].browse(options["main_company_id"])
        dst_curr = main_comp.currency_id
        translation = options.get("currency_translation", "cta")
        an_filter_ids = set(options.get("analytic_accounts") or [])
        if options.get("analytic_plans"):
            an_filter_ids.update(
                self.env["account.analytic.account"]
                .search([("plan_id", "in", options["analytic_plans"])])
                .ids
            )
        target_an_id = col_group.get("analytic_account_id")

        rows = self._query_move_line_dicts(full_dom, options, ctx)
        total = 0.0
        count = 0
        out_rows = []
        avg_date = d_from + (d_to - d_from) // 2 if d_from and d_to else d_to
        for r in rows:
            ratio = 1.0
            if target_an_id or an_filter_ids:
                dist = r.get("analytic_distribution") or {}
                if target_an_id:
                    ratio = self._analytic_ratio_for_keys(dist, {target_an_id})
                elif an_filter_ids:
                    ratio = self._analytic_ratio_for_keys(dist, an_filter_ids)
                if abs(ratio) < 1e-9:
                    continue
            bal = (r["balance"] or 0.0) * ratio
            dr = (r["debit"] or 0.0) * ratio
            cr = (r["credit"] or 0.0) * ratio
            src_cid = r["company_id"]
            if src_cid != main_comp.id:
                src_comp = self.env["res.company"].browse(src_cid)
                acc_type = r.get("account_type") or ""
                if translation == "current":
                    cdate = d_to
                elif acc_type.startswith(("income", "expense")):
                    cdate = avg_date
                elif acc_type.startswith("equity"):
                    cdate = r["date"]
                else:
                    cdate = d_to
                bal = self._convert_amount(bal, src_comp.currency_id, dst_curr, cdate, main_comp)
                dr = self._convert_amount(dr, src_comp.currency_id, dst_curr, cdate, main_comp)
                cr = self._convert_amount(cr, src_comp.currency_id, dst_curr, cdate, main_comp)
            total += bal
            count += 1
            out_rows.append({**r, "balance": bal, "debit": dr, "credit": cr})
        return total, count, out_rows

    def _analytic_ratio_for_keys(self, dist: dict, target_ids: set[int]) -> float:
        pct = 0.0
        for raw_key, weight in dist.items():
            key_ids = {int(part) for part in str(raw_key).split(",") if part.strip().isdigit()}
            if key_ids.intersection(target_ids):
                pct += float(weight or 0.0)
        return pct / 100.0

    def _query_move_line_dicts(self, domain: list, options: dict, ctx: dict) -> list[dict]:
        """Overrideable row fetch delegating cleanly to ORM search_read under active context."""
        aml = self.env["account.move.line"].with_context(ctx)
        lines = aml.search(domain, order="date asc, id asc")
        if not lines:
            return []
        result = []
        for ln in lines:
            result.append(
                {
                    "id": ln.id,
                    "move_id": ln.move_id.id,
                    "move_name": ln.move_id.name or "",
                    "name": ln.name or ln.move_id.name or "",
                    "date": ln.date,
                    "date_maturity": ln.date_maturity,
                    "invoice_date": ln.move_id.invoice_date or ln.date,
                    "account_id": ln.account_id.id,
                    "account_code": ln.account_id.code or "",
                    "account_name": ln.account_id.name or "",
                    "account_type": ln.account_id.account_type or "",
                    "partner_id": ln.partner_id.id or False,
                    "partner_name": ln.partner_id.display_name if ln.partner_id else "",
                    "journal_id": ln.journal_id.id,
                    "journal_code": ln.journal_id.code or "",
                    "journal_name": ln.journal_id.name or "",
                    "currency_id": ln.currency_id.id,
                    "company_id": ln.company_id.id,
                    "debit": ln.debit,
                    "credit": ln.credit,
                    "balance": ln.balance,
                    "amount_currency": ln.amount_currency,
                    "amount_residual": ln.amount_residual,
                    "amount_residual_currency": ln.amount_residual_currency,
                    "matching_number": ln.matching_number or "",
                    "analytic_distribution": ln.analytic_distribution or {},
                    "deferred_start_date": ln.deferred_start_date,
                    "deferred_end_date": ln.deferred_end_date,
                    "tax_line_id": ln.tax_line_id.id or False,
                    "tax_ids": ln.tax_ids.ids,
                }
            )
        return result

    def _account_codes_domain(self, formula: str) -> list[tuple[int, str | None, list]]:
        """Parse account_codes algebra into signed (sign, dc_mode, domain) clauses."""
        compact = (formula or "").replace(" ", "")
        clauses = []
        for raw_tok in _split_top_level_terms(compact):
            sign = -1 if raw_tok.startswith("-") else 1
            body = raw_tok[1:] if raw_tok[:1] in "+-" else raw_tok
            if body.startswith("tag(") and body.endswith(")"):
                tag_ref = body[4:-1].strip().strip("'\"")
                tag = (
                    self.env.ref(tag_ref, raise_if_not_found=False)
                    if "." in tag_ref
                    else self.env["account.account.tag"].search([("name", "=", tag_ref)], limit=1)
                )
                clauses.append(
                    (sign, None, [("account_id.tag_ids", "in", tag.ids if tag else [-1])])
                )
                continue
            body_clean = body.replace("\\(", "(")
            match = ACCT_PART_RE.match(body_clean)
            if not match:
                continue
            prefix, excl_raw, dc_mode = match.group(2) or "", match.group(3) or "", match.group(4)
            dom = [("account_id.code", "=like", f"{prefix}%")] if prefix else []
            for ex in [x.strip() for x in excl_raw.split(",") if x.strip()]:
                dom.append(("account_id.code", "not =like", f"{ex}%"))
            clauses.append((sign, dc_mode, dom))
        return clauses

    def _report_engine_domain(self, expr, options: dict, col_group: dict) -> float:
        dom = ast.literal_eval((expr.formula or "[]").strip())
        total, count, _rows = self._fetch_aml_totals(dom, options, col_group, expr.date_scope)
        return _apply_domain_subformula(total, count, expr.subformula)

    def _report_engine_tax_tags(self, expr, options: dict, col_group: dict) -> float:
        raw = (expr.formula or "").strip()
        if not raw:
            return 0.0
        tag_env = self.env["account.account.tag"]
        pos_tags = tag_env.search(
            [("applicability", "=", "taxes"), ("name", "in", [f"+{raw}", raw])]
        )
        neg_tags = tag_env.search([("applicability", "=", "taxes"), ("name", "=", f"-{raw}")])
        total = 0.0
        if pos_tags:
            val_p, _c, _r = self._fetch_aml_totals(
                [("tax_tag_ids", "in", pos_tags.ids)], options, col_group, expr.date_scope
            )
            total += val_p
        if neg_tags:
            val_n, _c, _r = self._fetch_aml_totals(
                [("tax_tag_ids", "in", neg_tags.ids)], options, col_group, expr.date_scope
            )
            total -= val_n
        sub = (expr.subformula or "").strip()
        return -total if sub == "-sum" else total

    def _report_engine_account_codes(self, expr, options: dict, col_group: dict) -> float:
        total = 0.0
        for sign, dc_mode, dom in self._account_codes_domain(expr.formula):
            if dc_mode in ("D", "C"):
                _t, _c, rows = self._fetch_aml_totals(dom, options, col_group, expr.date_scope)
                by_acc = {}
                for r in rows:
                    by_acc[r["account_id"]] = by_acc.get(r["account_id"], 0.0) + r["balance"]
                matched = sum(b for b in by_acc.values() if (b > 0 if dc_mode == "D" else b < 0))
                total += sign * matched
            else:
                val, _c, _r = self._fetch_aml_totals(dom, options, col_group, expr.date_scope)
                total += sign * val
        return total

    def _report_engine_external(
        self, expr, options: dict, col_group: dict
    ) -> tuple[float, list[dict]]:
        d_from, d_to = self._resolve_date_scope(col_group["date"], expr.date_scope)
        dom = [
            ("target_report_expression_id", "=", expr.id),
            ("company_id", "in", options["company_ids"]),
            ("date", "<=", d_to),
        ]
        formula_mode = (expr.formula or "").strip()
        sub = (expr.subformula or "").strip()
        use_latest = "most_recent" in formula_mode or "most_recent" in sub
        if not use_latest and d_from:
            dom.append(("date", ">=", d_from))
        ext_env = self.env["account.report.external.value"]
        recs = (
            ext_env.search(dom, order="date desc, id desc")
            if ext_env.has_access("read")
            else ext_env
        )
        main_comp = self.env["res.company"].browse(options["main_company_id"])
        carry_info = [
            {
                "name": r.name,
                "date": str(r.date),
                "value": r.value,
                "origin": (
                    f"{r.carryover_origin_report_line_id.name} "
                    f"({r.carryover_origin_expression_label})"
                )
                if r.carryover_origin_report_line_id
                else "",
            }
            for r in recs
            if r.carryover_origin_report_line_id
        ]
        if not recs:
            val = 0.0
        elif use_latest:
            top = recs[0]
            val = self._convert_amount(
                top.value, top.company_id.currency_id, main_comp.currency_id, d_to, main_comp
            )
        else:
            val = sum(
                self._convert_amount(
                    r.value, r.company_id.currency_id, main_comp.currency_id, d_to, main_comp
                )
                for r in recs
            )
        if rnd := SUBFORMULA_ROUND_RE.search(sub):
            val = round(val, int(rnd.group(1)))
        return val, carry_info

    def _report_engine_text(self, expr, options: dict, col_group: dict) -> str:
        return (expr.formula or "").strip()

    def _resolve_reference_token(self, model_name: str, token: str) -> str | None:
        text = (token or "").strip()
        if not text:
            return None
        if "," in text:
            left, right = [part.strip() for part in text.split(",", 1)]
            if left in self.env and right.isdigit():
                found = self.env[left].browse(int(right)).exists()
                return found.display_name if found else ""
        if model_name and model_name in self.env and text.isdigit():
            found = self.env[model_name].browse(int(text)).exists()
            return found.display_name if found else ""
        if "." in text and text not in self.env:
            found = self.env.ref(text, raise_if_not_found=False)
            if found:
                return found.display_name
        return None

    def _report_engine_reference(self, expr, options: dict, col_group: dict) -> str:
        raw = (expr.formula or "").strip()
        sub = (expr.subformula or "").strip()
        model_name = expr.model_id.model if expr.model_id else (raw if raw in self.env else "")
        resolved = self._resolve_reference_token(model_name, sub)
        if resolved is not None:
            return resolved
        _d_from, d_to = self._resolve_date_scope(col_group["date"], expr.date_scope)
        ext_env = self.env["account.report.external.value"]
        if ext_env.has_access("read"):
            latest = ext_env.search(
                [
                    ("target_report_expression_id", "=", expr.id),
                    ("company_id", "in", options["company_ids"]),
                    ("date", "<=", d_to),
                ],
                order="date desc, id desc",
                limit=1,
            )
            if latest:
                from_text = self._resolve_reference_token(model_name, latest.text_value or "")
                if from_text is not None:
                    return from_text
                if latest.value and model_name in self.env:
                    found = self.env[model_name].browse(int(latest.value)).exists()
                    return found.display_name if found else ""
        from_raw = self._resolve_reference_token(model_name, raw)
        if from_raw is not None:
            return from_raw
        return "" if model_name and raw == model_name else raw

    def _execute_account_code_action(self, options: dict, params: dict) -> dict:
        self.ensure_one()
        self._check_report_read_access()
        resolved = self.get_options(options)
        codes = params.get("account_codes") or params.get("codes") or []
        if isinstance(codes, str):
            codes = [codes]
        domain = [("company_id", "in", resolved["company_ids"])]
        if codes:
            code_clauses = []
            for code in codes:
                code_clauses.append(("account_id.code", "=like", f"{code}%"))
            if len(code_clauses) > 1:
                domain.extend(["|"] * (len(code_clauses) - 1))
            domain.extend(code_clauses)
        if params.get("date_from"):
            domain.append(("date", ">=", params["date_from"]))
        if params.get("date_to"):
            domain.append(("date", "<=", params["date_to"]))
        return {
            "type": "ir.actions.act_window",
            "name": params.get("name") or self.env._("Journal Items"),
            "res_model": "account.move.line",
            "view_mode": "list,form",
            "views": [(False, "list"), (False, "form")],
            "domain": domain,
        }

    def _aggregation_compute_formula_result(
        self, expr, options: dict, col_group: dict, namespace: dict, children_values: list[float]
    ) -> float:
        sub = (expr.subformula or "").strip()
        if cm := SUBFORMULA_CROSS_RE.match(sub):
            target_ref, forced_scope = cm.group(1), cm.group(2)
            target = (
                self.browse(int(target_ref)).exists()
                if target_ref.isdigit()
                else self.env.ref(target_ref, raise_if_not_found=False)
            )
            if not target:
                return 0.0
            child_opts = target.get_options(
                {
                    "date": dict(col_group["date"]),
                    "all_entries": options.get("all_entries"),
                    "cash_basis": options.get("cash_basis"),
                }
            )
            cg = dict(
                child_opts["column_groups"][0],
                forced_domain=list(col_group.get("forced_domain") or []),
                analytic_account_id=col_group.get("analytic_account_id"),
            )
            if forced_scope:
                nf, nt = self._resolve_date_scope(col_group["date"], forced_scope)
                cg["date"] = {**cg["date"], "date_from": str(nf or nt), "date_to": str(nt)}
            other_ns = target._compute_namespace(child_opts, cg)
            d_from = fields.Date.to_date(cg["date"]["date_from"])
            d_to = fields.Date.to_date(cg["date"]["date_to"])
            return _eval_safe_arithmetic(expr.formula, other_ns, (d_to - d_from).days + 1)
        if (expr.formula or "").strip() == "sum_children":
            raw_val = sum(children_values)
        else:
            d_from, d_to = self._resolve_date_scope(col_group["date"], expr.date_scope)
            ndays = ((d_to - d_from).days + 1) if d_from and d_to else 1
            raw_val = _eval_safe_arithmetic(expr.formula, namespace, ndays)
        try:
            return _apply_aggregation_subformula(raw_val, sub, namespace)
        except ValueError as exc:
            raise UserError(
                self.env._(
                    "Invalid subformula on line '%(line)s' (expression '%(lbl)s'): %(detail)s",
                    line=expr.report_line_id.name or expr.report_line_id.code or "?",
                    lbl=expr.label,
                    detail=exc,
                )
            ) from exc

    def _compute_all_expression_values(
        self, options: dict, col_group: dict
    ) -> tuple[dict, dict, dict]:
        """Return (by_expr_id, namespace_code_label, carryover_by_expr_id)."""
        self.ensure_one()
        snap_env = self.env["account.report.snapshot"].sudo()
        snap_env._purge_outdated_engine_snapshots()
        snap_sig = None
        if (
            self.enable_snapshots
            and not options.get("all_entries")
            and not options.get("cash_basis")
            and not self._snapshot_forbidden()
        ):
            d_to = fields.Date.to_date(col_group["date"]["date_to"])
            if d_to < fields.Date.context_today(self):
                cg_date = col_group["date"]
                snap_sig = {
                    "cids": options["company_ids"],
                    "date": {
                        "mode": cg_date.get("mode"),
                        "date_from": cg_date.get("date_from"),
                        "date_to": cg_date.get("date_to"),
                    },
                    "dom": col_group.get("forced_domain"),
                    "an": col_group.get("analytic_account_id"),
                }
                hit = self._find_expression_snapshot(snap_env, options, d_to, snap_sig)
                if hit and hit.serialized_options == snap_sig and isinstance(hit.result, dict):
                    res = hit.result
                    return (
                        {int(k): v for k, v in (res.get("by_id") or {}).items()},
                        res.get("ns") or {},
                        {int(k): v for k, v in (res.get("carry") or {}).items()},
                    )

        lines = self.line_ids.sorted(key=lambda r: (r.sequence, r.id))
        handler = self._get_custom_handler()
        by_id, ns, carry = {}, {}, {}
        pending_aggs = []
        for ln in lines:
            for expr in ln.expression_ids:
                eng = expr.engine
                if eng == "domain":
                    val = self._report_engine_domain(expr, options, col_group)
                elif eng == "tax_tags":
                    val = self._report_engine_tax_tags(expr, options, col_group)
                elif eng == "account_codes":
                    val = self._report_engine_account_codes(expr, options, col_group)
                elif eng == "external":
                    val, c_info = self._report_engine_external(expr, options, col_group)
                    if c_info:
                        carry[expr.id] = c_info
                elif eng == "custom" and handler is not None:
                    fn = getattr(handler, expr.formula.strip(), None)
                    val = fn(self, options, col_group, expr) if fn else 0.0
                elif eng == "text":
                    val = self._report_engine_text(expr, options, col_group)
                    if (expr.label or "").startswith("_cell_label_") and (
                        options.get("export_mode") == "file"
                    ):
                        continue
                elif eng == "reference":
                    val = self._report_engine_reference(expr, options, col_group)
                elif eng == "aggregation":
                    pending_aggs.append((ln, expr))
                    continue
                else:
                    val = 0.0
                by_id[expr.id] = val
                if ln.code:
                    ns[f"{ln.code}.{expr.label}"] = val

        # Multi-pass aggregation resolution (deepest lines first)
        depth_sorted = sorted(pending_aggs, key=lambda pair: -(pair[0].hierarchy_level or 0))
        for _pass in range(max(1, len(depth_sorted))):
            changed = False
            for ln, expr in depth_sorted:
                child_vals = [
                    float(by_id.get(ce.id, 0.0))
                    for ch in ln.children_ids
                    for ce in ch.expression_ids
                    if ce.label == expr.label and isinstance(by_id.get(ce.id, 0.0), (int, float))
                ]
                new_val = self._aggregation_compute_formula_result(
                    expr, options, col_group, ns, child_vals
                )
                if by_id.get(expr.id) != new_val:
                    by_id[expr.id] = new_val
                    if ln.code:
                        ns[f"{ln.code}.{expr.label}"] = new_val
                    changed = True
            if not changed:
                break

        if snap_sig is not None:
            snapshot = snap_env.create(
                {
                    "report_id": self.id,
                    "engine_func": "all_expressions",
                    "engine_version": ENGINE_VERSION,
                    "serialized_options": snap_sig,
                    "serialized_formulas_dict": self._get_snapshot_formulas_dict(),
                    "company_id": options["main_company_id"],
                    "date": fields.Date.to_date(col_group["date"]["date_to"]),
                    "result": {
                        "by_id": {str(k): v for k, v in by_id.items()},
                        "ns": ns,
                        "carry": {str(k): v for k, v in carry.items()},
                    },
                }
            )
            try:
                with self.env.cr.savepoint():
                    snap_env._acquire_snapshot_lock()
            except Exception:
                snapshot.unlink()
                self.env["account.lock_exception"]._trigger_report_snapshot_creation(
                    at=fields.Datetime.now() + timedelta(minutes=5)
                )
                return by_id, ns, carry
        return by_id, ns, carry

    def _compute_namespace(self, options: dict, col_group: dict) -> dict:
        _by_id, ns, _carry = self._compute_all_expression_values(options, col_group)
        return ns

    def _find_expression_snapshot(self, snap_env, options: dict, d_to, snap_sig: dict):
        formulas = self._get_snapshot_formulas_dict()
        self.env.flush_all()
        self.env.cr.execute(
            """
            SELECT id
              FROM account_report_snapshot
             WHERE report_id = %s
               AND engine_func = 'all_expressions'
               AND engine_version = %s
               AND company_id = %s
               AND date = %s
               AND invalidated = FALSE
               AND serialized_options = %s::jsonb
               AND serialized_formulas_dict @> %s::jsonb
             LIMIT 1
            """,
            (
                self.id,
                ENGINE_VERSION,
                options["main_company_id"],
                d_to,
                json.dumps(snap_sig),
                json.dumps(formulas),
            ),
        )
        row = self.env.cr.fetchone()
        return snap_env.browse(row[0]).exists() if row else snap_env

    def _grouped_snapshot_partition_key(self, options: dict, line_id=None) -> tuple:
        cols_by_cg: dict = {}
        for col in options.get("columns") or []:
            cols_by_cg.setdefault(col.get("column_group_key"), []).append(
                col.get("expression_label")
            )
        key = tuple(
            (
                cg.get("key"),
                (cg.get("date") or {}).get("date_from"),
                (cg.get("date") or {}).get("date_to"),
                tuple(cg.get("forced_domain") or ()),
                cg.get("analytic_account_id"),
                tuple(cols_by_cg.get(cg.get("key"), ())),
            )
            for cg in options.get("column_groups") or []
            if not cg.get("is_budget")
        )
        if line_id is not None:
            key += (("line", int(line_id)),)
        return key

    def _grouped_snapshot_candidates(self, snap_env, options: dict, d_to, groupby: str):
        formulas = self._get_snapshot_formulas_dict()
        self.env.flush_all()
        self.env.cr.execute(
            """
            SELECT id
              FROM account_report_snapshot
             WHERE report_id = %s
               AND engine_func = 'grouped'
               AND engine_version = %s
               AND company_id = %s
               AND date = %s
               AND groupby = %s
               AND invalidated = FALSE
               AND serialized_formulas_dict @> %s::jsonb
             ORDER BY id DESC
            """,
            (
                self.id,
                ENGINE_VERSION,
                options["main_company_id"],
                d_to,
                groupby,
                json.dumps(formulas),
            ),
        )
        ids = [row[0] for row in self.env.cr.fetchall()]
        return snap_env.browse(ids).exists()

    def _read_grouped_snapshot_rows(
        self, snap_env, options: dict, d_to, groupby: str, partition_key, snap_key=None
    ):
        for snap in self._grouped_snapshot_candidates(snap_env, options, d_to, groupby):
            result = snap_env._read_result_partitions(snap.result)
            if not isinstance(result, dict):
                continue
            for part in result.get("partitions") or []:
                if part.get("key") == partition_key and isinstance(part.get("rows"), list):
                    return part["rows"]
            if (
                snap_key is not None
                and snap.serialized_options == snap_key
                and isinstance(result.get("rows"), list)
            ):
                return result["rows"]
        return None

    def _store_grouped_snapshot_rows(
        self,
        snap_env,
        options: dict,
        d_to,
        groupby: str,
        partition_key,
        snap_key: dict,
        rows: list[dict],
    ) -> None:
        candidates = self._grouped_snapshot_candidates(snap_env, options, d_to, groupby)
        if candidates:
            target = candidates[0]
            result = snap_env._read_result_partitions(target.result or {})
            partitions = [
                p
                for p in (result.get("partitions") or [])
                if p.get("key") != partition_key
            ]
            partitions.append({"key": partition_key, "rows": rows})
            target.write({"result": {"partitions": partitions}})
            return
        snap_env.create(
            {
                "report_id": self.id,
                "engine_func": "grouped",
                "engine_version": ENGINE_VERSION,
                "serialized_options": snap_key,
                "serialized_formulas_dict": self._get_snapshot_formulas_dict(),
                "company_id": options["main_company_id"],
                "date": d_to,
                "groupby": groupby,
                "result": {"partitions": [{"key": partition_key, "rows": rows}]},
            }
        )

    def _budget_map(self, budget_id: int, date_cfg: dict) -> dict[int, float]:
        d_from = fields.Date.to_date(date_cfg["date_from"])
        d_to = fields.Date.to_date(date_cfg["date_to"])
        items = self.env["account.report.budget.item"].search(
            [("budget_id", "=", budget_id), ("date", ">=", d_from), ("date", "<=", d_to)]
        )
        totals: dict[int, float] = {}
        for it in items:
            totals[it.account_id.id] = totals.get(it.account_id.id, 0.0) + it.amount
        return totals

    def _account_ids_matching_expr(self, expr) -> list[int]:
        if expr.engine == "domain":
            dom = ast.literal_eval((expr.formula or "[]").strip())
            acc_dom = []
            for term in dom:
                if (
                    isinstance(term, (list, tuple))
                    and len(term) == 3
                    and str(term[0]).startswith("account_id.")
                ):
                    acc_dom.append((term[0].split(".", 1)[1], term[1], term[2]))
            if acc_dom:
                return self.env["account.account"].search(acc_dom).ids
        elif expr.engine == "account_codes":
            ids = set()
            for sign, _dc, dom in self._account_codes_domain(expr.formula):
                acc_dom = [(t[0].split(".", 1)[1], t[1], t[2]) for t in dom if isinstance(t, tuple)]
                found = set(self.env["account.account"].search(acc_dom).ids)
                ids = ids | found if sign > 0 else ids - found
            return list(ids)
        return []

    def _make_cell(self, raw_val, col_def: dict, options: dict, extra: dict | None = None) -> dict:
        curr = self.env["res.company"].browse(options["main_company_id"]).currency_id
        fig = col_def.get("figure_type") or "monetary"
        text, is_zero, is_neg = format_figure(
            raw_val,
            fig,
            curr,
            rounding_unit=options.get("rounding_unit", "decimals"),
            negative_format=options.get("negative_format", "minus_before"),
            blank_if_zero=bool(col_def.get("blank_if_zero")),
            show_symbol=bool(options.get("show_currency_symbol")),
        )
        cell = {
            "name": text,
            "no_format": raw_val,
            "figure_type": fig,
            "expression_label": col_def.get("expression_label"),
            "column_group_key": col_def.get("column_group_key"),
            "is_zero": is_zero,
            "is_negative": is_neg,
            "shaded": bool(col_def.get("shaded")),
            "auditable": False,
            "editable": False,
            "color_class": "text-danger"
            if (is_neg and options.get("highlight_negative", True))
            else "",
        }
        if extra:
            safe_extra = dict(extra)
            if "name" in safe_extra:
                safe_extra["audit_name"] = safe_extra.pop("name")
            cell.update(safe_extra)
        return cell

    def _append_growth_and_line_pct(self, lines: list[dict], options: dict) -> None:
        if options.get("analytic_coverage_comparison"):
            for ln in lines:
                cols = ln.get("columns") or []
                if len(cols) >= 2:
                    ln["column_percent_comparison_data"] = (
                        self._compute_analytic_coverage_comparison(
                            cols[0].get("no_format"), cols[1].get("no_format")
                        )
                    )
        if options.get("has_growth_column"):
            disp_mode = options["comparison"].get("display_mode", "percentage")
            order = options["comparison"].get("period_order", "descending")
            curr = self.env["res.company"].browse(options["main_company_id"]).currency_id
            for ln in lines:
                cols = ln["columns"]
                if len(cols) < 2:
                    continue
                v_cur = (
                    cols[0].get("no_format") if order == "descending" else cols[1].get("no_format")
                )
                v_prv = (
                    cols[1].get("no_format") if order == "descending" else cols[0].get("no_format")
                )
                green_pos = ln.get("green_on_positive", True)
                if v_cur is None or v_prv is None:
                    cols.append(
                        {
                            "name": "",
                            "no_format": None,
                            "figure_type": "percentage",
                            "is_zero": True,
                            "color_class": "text-muted",
                        }
                    )
                    continue
                diff = float(v_cur) - float(v_prv)
                if disp_mode == "amount":
                    txt, is_z, is_n = format_figure(
                        diff,
                        "monetary",
                        curr,
                        options.get("rounding_unit", "decimals"),
                        options.get("negative_format", "minus_before"),
                    )
                    good = (diff >= 0) if green_pos else (diff <= 0)
                    cols.append(
                        {
                            "name": txt,
                            "no_format": diff,
                            "figure_type": "monetary",
                            "is_zero": is_z,
                            "color_class": "text-muted"
                            if is_z
                            else ("text-success" if good else "text-danger"),
                        }
                    )
                elif abs(float(v_prv)) < 1e-9:
                    cols.append(
                        {
                            "name": "n/a",
                            "no_format": None,
                            "figure_type": "percentage",
                            "is_zero": True,
                            "color_class": "text-muted",
                        }
                    )
                else:
                    pct = (diff / abs(float(v_prv))) * 100.0
                    good = (pct >= 0) if green_pos else (pct <= 0)
                    cols.append(
                        {
                            "name": f"{pct:.1f}%",
                            "no_format": pct,
                            "figure_type": "percentage",
                            "is_zero": abs(pct) < 1e-6,
                            "color_class": "text-success" if good else "text-danger",
                        }
                    )
        base_id = options.get("line_comparison_id")
        if base_id:
            target = next((ln for ln in lines if ln["id"] == base_id), None)
            base_val = (
                target["columns"][0].get("no_format") if target and target["columns"] else None
            )
            for ln in lines:
                val = ln["columns"][0].get("no_format") if ln["columns"] else None
                if val is None or base_val is None or abs(float(base_val)) < 1e-9:
                    ln["columns"].append(
                        {
                            "name": "n/a" if val is not None else "",
                            "no_format": None,
                            "figure_type": "percentage",
                            "is_zero": True,
                            "shaded": True,
                            "color_class": "text-muted",
                        }
                    )
                else:
                    pct = (float(val) / float(base_val)) * 100.0
                    ln["columns"].append(
                        {
                            "name": f"{pct:.1f}%",
                            "no_format": pct,
                            "figure_type": "percentage",
                            "is_zero": abs(pct) < 1e-6,
                            "shaded": True,
                            "color_class": "",
                        }
                    )

    def _compute_analytic_coverage_comparison(self, cur_val, prev_val) -> dict | None:
        if cur_val is None or prev_val is None:
            return None
        try:
            cur_f = float(cur_val)
            prev_f = float(prev_val)
        except (TypeError, ValueError):
            return None
        base = abs(prev_f) if abs(prev_f) > 1e-9 else abs(cur_f)
        if abs(base) < 1e-9:
            pct = 0.0
        else:
            pct = (abs(cur_f) / base) * 100.0
        return {
            "name": f"{pct:.1f}%",
            "no_format": pct,
            "figure_type": "percentage",
            "is_zero": abs(pct) < 1e-6,
            "color_class": "",
            "green_on_positive": False,
        }

    def _build_static_lines(self, options: dict) -> list[dict]:
        """Compile lines for declarative expression-driven financial statements."""
        col_groups = options["column_groups"]
        leaf_cols = [c for c in options["columns"] if not c.get("is_comparison")]
        all_vals, all_carry = {}, {}
        budget_maps = {}
        for cg in col_groups:
            if cg.get("is_budget"):
                budget_maps[cg["budget_id"]] = self._budget_map(cg["budget_id"], cg["date"])
            else:
                by_id, _ns, carry = self._compute_all_expression_values(options, cg)
                all_vals[cg["key"]] = by_id
                all_carry[cg["key"]] = carry

        root_lines = self.line_ids.filtered(lambda ln: not ln.parent_id).sorted(
            key=lambda r: (r.sequence, r.id)
        )
        unfolded_set = set(options.get("unfolded_lines") or [])
        unfold_all = bool(options.get("unfold_all"))
        totals_below = bool(options.get("totals_below_sections"))
        result: list[dict] = []

        def _budget_namespace(bmap: dict[int, float]) -> dict[str, float]:
            ns: dict[str, float] = {}
            all_lines = self.line_ids.sorted(key=lambda r: (r.sequence, r.id))
            for rec_ln in all_lines:
                acc_ids = set()
                has_leaf = False
                for expr in rec_ln.expression_ids:
                    if expr.engine in ("domain", "account_codes", "tax_tags"):
                        has_leaf = True
                        acc_ids.update(self._account_ids_matching_expr(expr))
                if has_leaf and rec_ln.code:
                    val = sum(bmap.get(aid, 0.0) for aid in acc_ids)
                    ns[rec_ln.code] = val
                    for expr in rec_ln.expression_ids:
                        ns[f"{rec_ln.code}.{expr.label}"] = val
            d_from = fields.Date.to_date(options["date"]["date_from"])
            d_to = fields.Date.to_date(options["date"]["date_to"])
            ndays = max(1, (d_to - d_from).days + 1)
            for _pass in range(4):
                for rec_ln in all_lines:
                    if not rec_ln.code:
                        continue
                    for expr in rec_ln.expression_ids:
                        if expr.engine == "aggregation" and expr.formula:
                            val = _eval_safe_arithmetic(expr.formula, ns, ndays)
                            ns[f"{rec_ln.code}.{expr.label}"] = val
                            if expr.label == "balance":
                                ns[rec_ln.code] = val
            return ns

        budget_ns = {bid: _budget_namespace(bmap) for bid, bmap in budget_maps.items()}

        def _budget_sum_for_line(ln, bid: int, elbl: str) -> float:
            ns = budget_ns.get(bid) or {}
            if ln.code and f"{ln.code}.{elbl}" in ns:
                return ns[f"{ln.code}.{elbl}"]
            if ln.children_ids:
                return sum(_budget_sum_for_line(ch, bid, elbl) for ch in ln.children_ids)
            bmap = budget_maps.get(bid) or {}
            acc_ids = set()
            for expr in ln.expression_ids:
                acc_ids.update(self._account_ids_matching_expr(expr))
            return sum(bmap.get(aid, 0.0) for aid in acc_ids)

        def _emit(ln, parent_dict_id: str | None = None, depth: int = 0) -> None:
            line_id = encode_line_id([(None, "account.report.line", ln.id)])
            eff_gb = (
                ln.user_groupby or ln.groupby or self.user_groupby or self.groupby or ""
            ).strip()
            has_children = bool(ln.children_ids)
            can_expand = (
                has_children
                or bool(
                    eff_gb
                    and any(
                        e.engine in ("domain", "account_codes", "tax_tags")
                        for e in ln.expression_ids
                    )
                )
            ) and ln.foldability != "never_unfolded"
            is_unfolded = (
                True
                if ln.foldability == "always_unfolded"
                else (unfold_all or line_id in unfolded_set)
            )
            expr_by_label = {e.label: e for e in ln.expression_ids}
            cell_labels = {}
            if options.get("export_mode") != "file":
                for e in ln.expression_ids:
                    if (e.label or "").startswith("_cell_label_") and e.engine == "text":
                        cell_labels[e.label[len("_cell_label_") :]] = (e.formula or "").strip()
            first_expr = ln.expression_ids[:1]
            green_pos = bool(first_expr.green_on_positive) if first_expr else True

            cells = []
            for col in leaf_cols:
                gkey = col["column_group_key"]
                elbl = col["expression_label"]
                expr = expr_by_label.get(elbl)
                if col.get("is_budget"):
                    bid = col["budget_id"]
                    bval = _budget_sum_for_line(ln, bid, elbl)
                    cells.append(self._make_cell(bval, col, options))
                    actual_val = cells[0]["no_format"] if cells else 0.0
                    if abs(bval) > 1e-9:
                        pct = (
                            (float(actual_val or 0.0) / abs(bval)) * 100.0 * (-1 if bval < 0 else 1)
                        )
                        cells.append(
                            {
                                "name": f"{pct:.1f}%",
                                "no_format": pct,
                                "figure_type": "percentage",
                                "is_zero": False,
                                "color_class": "text-success"
                                if (pct >= 0 if green_pos else pct <= 0)
                                else "text-danger",
                            }
                        )
                    else:
                        cells.append(
                            {
                                "name": "n/a",
                                "no_format": None,
                                "figure_type": "percentage",
                                "is_zero": True,
                                "color_class": "text-muted",
                            }
                        )
                    continue
                if not expr:
                    cells.append(
                        {
                            "name": "",
                            "no_format": None,
                            "figure_type": col["figure_type"],
                            "is_zero": True,
                            "shaded": bool(col.get("shaded")),
                        }
                    )
                    continue
                raw_val = all_vals.get(gkey, {}).get(expr.id, 0.0)
                col_eff = {
                    **col,
                    "figure_type": expr.figure_type or col["figure_type"],
                    "blank_if_zero": expr.blank_if_zero or col["blank_if_zero"],
                }
                editable = bool(
                    expr.engine == "external"
                    and "editable" in (expr.subformula or "")
                    and options.get("can_edit")
                )
                auditable = bool(
                    expr.auditable and expr.engine in ("domain", "account_codes", "tax_tags")
                )
                cinfo = all_carry.get(gkey, {}).get(expr.id) or []
                cell_label = cell_labels.get(elbl)
                cells.append(
                    self._make_cell(
                        raw_val,
                        col_eff,
                        options,
                        extra={
                            "report_expression_id": expr.id,
                            "report_line_id": ln.id,
                            "auditable": auditable,
                            "editable": editable,
                            "carryover_info": cinfo,
                            **({"cell_label": cell_label} if cell_label else {}),
                        },
                    )
                )

            all_zero = all(c.get("is_zero") or c.get("no_format") in (None, 0, 0.0) for c in cells)
            if ln.hide_if_zero and all_zero:
                return
            hide_header_vals = (
                has_children
                and totals_below
                and is_unfolded
                and any(c.get("no_format") is not None for c in cells)
            )
            display_cells = (
                [
                    {
                        "name": "",
                        "no_format": None,
                        "figure_type": c["figure_type"],
                        "is_zero": True,
                        "shaded": c.get("shaded"),
                    }
                    for c in cells
                ]
                if hide_header_vals
                else cells
            )
            level = ln.hierarchy_level if ln.hierarchy_level is not None else depth * 2
            is_section = depth == 0 and (
                has_children
                or not ln.expression_ids
                or (first_expr and first_expr.engine == "aggregation" and level == 0)
            )
            row = {
                "id": line_id,
                "name": ln.name,
                "code": ln.code or "",
                "level": 0 if is_section else max(1, min(6, level)),
                "is_section_bar": is_section,
                "is_total": False,
                "parent_id": parent_dict_id,
                "unfoldable": can_expand
                and not (has_children and ln.foldability == "always_unfolded"),
                "unfolded": is_unfolded,
                "groupby": eff_gb if not has_children else "",
                "columns": display_cells,
                "green_on_positive": green_pos,
                "horizontal_split_side": ln.horizontal_split_side or "left",
                "action_id": ln.action_id.id or False,
                "print_on_new_page": bool(ln.print_on_new_page),
                "report_line_id": ln.id,
                "model": "account.report.line",
                "res_id": ln.id,
            }
            if is_section and result:
                row["spacer_before"] = True
            result.append(row)
            if has_children and is_unfolded:
                for ch in ln.children_ids.sorted(key=lambda r: (r.sequence, r.id)):
                    _emit(ch, line_id, depth + 1)
                if hide_header_vals:
                    result.append(
                        {
                            "id": f"{line_id}|total~~",
                            "name": self.env._("Total %s", ln.name),
                            "level": max(1, row["level"]),
                            "is_section_bar": False,
                            "is_total": True,
                            "parent_id": line_id,
                            "unfoldable": False,
                            "unfolded": False,
                            "columns": cells,
                            "green_on_positive": green_pos,
                            "horizontal_split_side": ln.horizontal_split_side or "left",
                        }
                    )
            elif not has_children and can_expand and is_unfolded and eff_gb:
                expanded = self._expand_declarative_line(
                    ln, line_id, eff_gb, options, budget_maps, offset=0
                )
                result.extend(expanded)

        for rln in root_lines:
            _emit(rln, None, 0)
        return result

    def _expand_declarative_line(
        self,
        ln,
        parent_line_id: str,
        groupby: str,
        options: dict,
        budget_maps: dict | None = None,
        offset: int = 0,
    ) -> list[dict]:
        """Group matching move lines of a declarative row by the active groupby field."""
        gb_field = groupby.split(",")[0].strip()
        expr = ln.expression_ids[:1]
        if not expr:
            return []
        snap_env = self.env["account.report.snapshot"].sudo()
        snap_key = None
        snap_partition_key = None
        if (
            self.enable_snapshots
            and offset == 0
            and not options.get("all_entries")
            and not options.get("cash_basis")
            and not self._snapshot_forbidden()
        ):
            d_to = fields.Date.to_date(options["date"]["date_to"])
            if d_to < fields.Date.context_today(self):
                snap_key = {
                    "line_id": ln.id,
                    "groupby": groupby,
                    "column_groups": [
                        {
                            k: cg.get(k)
                            for k in ("key", "date", "forced_domain", "analytic_account_id")
                        }
                        for cg in options.get("column_groups") or []
                    ],
                    "columns": [c.get("expression_label") for c in options.get("columns") or []],
                }
                snap_partition_key = self._grouped_snapshot_partition_key(options, ln.id)
                cached_rows = self._read_grouped_snapshot_rows(
                    snap_env, options, d_to, groupby, snap_partition_key
                )
                if cached_rows is not None:
                    return cached_rows
        col_groups = [cg for cg in options["column_groups"] if not cg.get("is_budget")]
        leaf_cols = [c for c in options["columns"] if not c.get("is_comparison")]
        budget_ids = options.get("selected_budget_ids") or []
        if budget_maps is None:
            budget_maps = {bid: self._budget_map(bid, options["date"]) for bid in budget_ids}
        buckets: dict = {}
        labels: dict = {}
        for cg in col_groups:
            gkey = cg["key"]
            if expr.engine == "domain":
                dom = ast.literal_eval((expr.formula or "[]").strip())
                _t, _c, rows = self._fetch_aml_totals(dom, options, cg, expr.date_scope)
                sign = -1.0 if (expr.subformula or "").strip().startswith("-") else 1.0
                for r in rows:
                    key = r.get(gb_field) or 0
                    if gb_field == "account_id":
                        labels[key] = f"{r['account_code']} {r['account_name']}".strip()
                    elif gb_field == "partner_id":
                        labels[key] = r["partner_name"] or self.env._("Unknown Partner")
                    elif gb_field == "journal_id":
                        labels[key] = r["journal_name"]
                    else:
                        labels[key] = r["move_name"] or str(key)
                    buckets.setdefault(key, {})[gkey] = (
                        buckets.get(key, {}).get(gkey, 0.0) + sign * r["balance"]
                    )
            elif expr.engine == "account_codes":
                for sign, _dc, dom in self._account_codes_domain(expr.formula):
                    _t, _c, rows = self._fetch_aml_totals(dom, options, cg, expr.date_scope)
                    for r in rows:
                        key = r.get(gb_field) or 0
                        labels[key] = (
                            f"{r['account_code']} {r['account_name']}".strip()
                            if gb_field == "account_id"
                            else str(key)
                        )
                        buckets.setdefault(key, {})[gkey] = (
                            buckets.get(key, {}).get(gkey, 0.0) + sign * r["balance"]
                        )
        if gb_field == "account_id" and budget_ids:
            for aid in self._account_ids_matching_expr(expr):
                if aid not in buckets and (
                    options.get("budget_show_all_accounts")
                    or any(budget_maps[bid].get(aid) for bid in budget_ids)
                ):
                    acc = self.env["account.account"].browse(aid)
                    labels[aid] = f"{acc.code} {acc.name}".strip()
                    buckets[aid] = {}

        sorted_keys = sorted(buckets.keys(), key=lambda k: labels.get(k, ""))
        limit = int(options.get("load_more_limit") or 500)
        page_keys = sorted_keys[offset : offset + limit]
        child_model = {
            "account_id": "account.account",
            "partner_id": "res.partner",
            "journal_id": "account.journal",
        }.get(gb_field, "account.move.line")
        out = []
        green_pos = bool(expr.green_on_positive)
        for key in page_keys:
            cid = encode_line_id([(None, "account.report.line", ln.id), (None, child_model, key)])
            gvals = buckets[key]
            cells = []
            for col in leaf_cols:
                if col.get("is_budget"):
                    bid = col["budget_id"]
                    bval = (
                        budget_maps.get(bid, {}).get(key, 0.0) if gb_field == "account_id" else 0.0
                    )
                    cells.append(
                        self._make_cell(
                            bval,
                            col,
                            options,
                            extra={
                                "editable": bool(
                                    gb_field == "account_id" and options.get("can_edit")
                                ),
                                "budget_id": bid,
                                "account_id": key,
                            },
                        )
                    )
                    actual = float(cells[0].get("no_format") or 0.0) if cells else 0.0
                    if abs(bval) > 1e-9:
                        pct = (actual / abs(bval)) * 100.0 * (-1 if bval < 0 else 1)
                        cells.append(
                            {
                                "name": f"{pct:.1f}%",
                                "no_format": pct,
                                "figure_type": "percentage",
                                "is_zero": False,
                                "color_class": "text-success"
                                if (pct >= 0 if green_pos else pct <= 0)
                                else "text-danger",
                            }
                        )
                    else:
                        cells.append(
                            {
                                "name": "n/a",
                                "no_format": None,
                                "figure_type": "percentage",
                                "is_zero": True,
                                "color_class": "text-muted",
                            }
                        )
                    continue
                val = gvals.get(col["column_group_key"], 0.0)
                cells.append(
                    self._make_cell(
                        val,
                        col,
                        options,
                        extra={
                            "auditable": True,
                            "report_expression_id": expr.id,
                            "report_line_id": ln.id,
                            "groupby_field": gb_field,
                            "groupby_id": key,
                        },
                    )
                )
            out.append(
                {
                    "id": cid,
                    "name": labels.get(key, ""),
                    "level": min(6, (ln.hierarchy_level or 2) + 1),
                    "parent_id": parent_line_id,
                    "unfoldable": False,
                    "unfolded": False,
                    "columns": cells,
                    "green_on_positive": green_pos,
                    "horizontal_split_side": ln.horizontal_split_side or "left",
                    "model": child_model,
                    "res_id": key,
                    "annotatable": child_model
                    in ("account.account", "res.partner", "account.move"),
                    "caret_options": [
                        {
                            "label": self.env._("Journal Items"),
                            "action": "open_journal_items",
                            "model": child_model,
                            "res_id": key,
                        }
                    ]
                    if gb_field == "account_id"
                    else [],
                }
            )
            if options.get("analytic_coverage_comparison") or (
                options.get("comparison") or {}
            ).get("analytic_coverage_comparison"):
                first_val = cells[0].get("no_format") if cells else None
                cmp_val = None
                if len(cells) > 1:
                    cmp_val = cells[1].get("no_format")
                pct_data = self._compute_analytic_coverage_comparison(first_val, cmp_val)
                out[-1]["column_percent_comparison_data"] = pct_data
        if snap_key is not None:
            self._store_grouped_snapshot_rows(
                snap_env,
                options,
                fields.Date.to_date(options["date"]["date_to"]),
                groupby,
                snap_partition_key,
                snap_key,
                out,
            )
        if offset + limit < len(sorted_keys):
            out.append(
                {
                    "id": f"{parent_line_id}|load_more~~{offset + limit}",
                    "name": self.env._(
                        "Load more... (%s remaining)", len(sorted_keys) - offset - limit
                    ),
                    "level": min(6, (ln.hierarchy_level or 2) + 1),
                    "parent_id": parent_line_id,
                    "is_load_more": True,
                    "offset": offset + limit,
                    "groupby": groupby,
                    "report_line_id": ln.id,
                    "columns": [
                        {"name": "", "no_format": None, "is_zero": True} for _ in options["columns"]
                    ],
                }
            )
        return out

    def _collect_warnings(self, options: dict) -> list[dict]:
        warnings = []
        d_to = fields.Date.to_date(options["date"]["date_to"])
        draft_cnt = self.env["account.move"].search_count(
            [
                ("company_id", "in", options["company_ids"]),
                ("state", "=", "draft"),
                ("date", "<=", d_to),
            ]
        )
        if draft_cnt and not options.get("all_entries"):
            warnings.append(
                {
                    "id": "unposted_entries",
                    "level": "info",
                    "message": self.env._(
                        "Unposted journal entries (%s) exist on or before the cutoff date.",
                        draft_cnt,
                    ),
                    "action_text": self.env._("Review entries"),
                    "action": {
                        "type": "ir.actions.act_window",
                        "name": self.env._("Draft Journal Entries"),
                        "res_model": "account.move",
                        "view_mode": "list,form",
                        "views": [(False, "list"), (False, "form")],
                        "domain": [
                            ("company_id", "in", options["company_ids"]),
                            ("state", "=", "draft"),
                            ("date", "<=", d_to),
                        ],
                    },
                }
            )
        tu_id = options.get("tax_unit")
        if tu_id and tu_id != "company_only":
            tu = self.env["account.tax.unit"].browse(int(tu_id)).exists()
            if tu and tu.main_company_id.id not in self.env.companies.ids:
                warnings.append(
                    {
                        "id": "inactive_tax_unit_main",
                        "level": "warning",
                        "message": self.env._(
                            "Activate Tax Unit main company (%s) before closing returns.",
                            tu.main_company_id.display_name,
                        ),
                    }
                )
        handler = self._get_custom_handler()
        if handler is not None and hasattr(handler, "_customize_warnings"):
            handler._customize_warnings(self, options, warnings)
        dismissed = set(options.get("dismissed_warnings") or [])
        return [w for w in warnings if w.get("id") not in dismissed]

    def get_annotations_from_client(self, options: dict) -> dict:
        self.ensure_one()
        cutoff = fields.Date.to_date(options["date"]["date_to"])
        anns = (
            self.env["account.report.annotation"]
            .sudo()
            .search([("date", "<=", cutoff)], order="date asc, id asc")
        )
        by_target: dict[str, list[dict]] = {}
        for ann in anns:
            msg = ann.message_id
            if not msg or not msg.model or not msg.res_id:
                continue
            key = f"{msg.model}:{msg.res_id}"
            body_text = HTML_TAG_RE.sub(" ", msg.body or "").strip()
            by_target.setdefault(key, []).append(
                {
                    "id": ann.id,
                    "message_id": msg.id,
                    "date": str(ann.date),
                    "date_formatted": format_date(self.env, ann.date),
                    "author": msg.author_id.display_name if msg.author_id else "",
                    "body": body_text,
                }
            )
        return by_target

    def _get_account_status_map(self, options: dict) -> dict[int, str]:
        if not options.get("allow_audit_status"):
            return {}
        audit_ret = (
            self.env["account.account"]
            .with_context(return_id=options.get("return_id"))
            ._active_audit_return()
        )
        if not audit_ret:
            return {}
        recs = self.env["account.audit.account.status"].search([("audit_id", "=", audit_ret.id)])
        return {r.account_id.id: r.status for r in recs}

    def _generate_lines(self, options: dict) -> list[dict]:
        handler = self._get_custom_handler()
        if handler is not None and hasattr(handler, "_dynamic_lines_generator"):
            lines = handler._dynamic_lines_generator(self, options)
        else:
            lines = self._build_static_lines(options)
        if not (handler is not None and getattr(handler, "_handles_growth_internally", False)):
            self._append_growth_and_line_pct(lines, options)
        if handler is not None and hasattr(handler, "_custom_line_postprocessor"):
            lines = handler._custom_line_postprocessor(self, options, lines)
        if options.get("hide_0_lines") == "always":
            lines = [
                ln
                for ln in lines
                if ln.get("is_section_bar")
                or ln.get("is_load_more")
                or any(
                    not c.get("is_zero") and c.get("no_format") not in (None, 0, 0.0)
                    for c in (ln.get("columns") or [])
                )
            ]
        if (
            options.get("show_deferred_account_warning")
            and len(options.get("company_ids") or []) == 1
        ):
            self._attach_deferred_warning_popups(lines, options)
        return lines

    def _attach_deferred_warning_popups(self, lines: list[dict], options: dict) -> None:
        default_accounts = self.env["account.report"]._get_default_deferred_accounts("expense")
        default_accounts |= self.env["account.report"]._get_default_deferred_accounts("revenue")
        if not default_accounts:
            return
        for ln in lines:
            if ln.get("model") != "account.account" or not ln.get("res_id"):
                continue
            acc = self.env["account.account"].browse(ln["res_id"])
            if acc not in default_accounts:
                continue
            for cell in ln.get("columns") or []:
                if cell.get("figure_type") not in ("monetary", "float", "percentage", "integer"):
                    continue
                dom = self._get_deferred_lines_without_deferral_entry_domain(options, acc, 0)
                if self.env["account.move.line"].search_count(dom):
                    cell["deferral_warning_popup_data"] = {
                        "account_id": acc.id,
                        "column_group_index": 0,
                    }
                break

    @api.model
    def action_set_account_audit_status(
        self, account_id: int, status: str, return_id=False
    ) -> dict:
        acc = (
            self.env["account.account"]
            .with_context(return_id=return_id)
            .browse(int(account_id))
            .exists()
        )
        if not acc:
            return {"status": status}
        acc.audit_status = status
        return {"account_id": acc.id, "status": acc.audit_status}

    def get_report_information(self, options=None) -> dict:
        self.ensure_one()
        self._check_report_read_access()
        resolved = self.get_options(options)
        lines = self._generate_lines(resolved)
        annotations = self.get_annotations_from_client(resolved)
        acc_statuses = self._get_account_status_map(resolved)
        for ln in lines:
            if ln.get("model") and ln.get("res_id"):
                tkey = f"{ln['model']}:{ln['res_id']}"
                if tkey in annotations:
                    ln["annotations"] = annotations[tkey]
                if ln["model"] == "account.account" and resolved.get("allow_audit_status"):
                    ln["audit_status"] = acc_statuses.get(ln["res_id"], "todo")
        payload = {
            "options": resolved,
            "column_headers_render_data": {
                "header_rows": resolved.get("column_headers") or [],
                "columns": resolved.get("columns") or [],
            },
            "lines": lines,
            "warnings": self._collect_warnings(resolved),
            "caret_options": {},
            "buttons": resolved.get("buttons") or [],
            "cog_buttons": resolved.get("cog_buttons") or [],
            "filters": {},
            "groups": {
                "analytic_accounting": self.env.user.has_group(
                    "analytic.group_analytic_accounting"
                ),
                "account_readonly": self.env.user.has_group("account.group_account_readonly"),
                "account_user": self.env.user.has_group("account.group_account_user"),
                "account_manager": self.env.user.has_group("account.group_account_manager"),
            },
            "annotations": annotations,
            "account_statuses": acc_statuses,
        }
        if resolved.get("accrual_mode"):
            target_date = fields.Date.to_date(resolved["date"].get("date_to"))
            info = self.get_accrual_list_info(target_date)
            payload["accrual_info"] = info
            payload["active_entries_action"] = info["active_entries_action"]
        return payload

    def get_report_information_readonly(self, options=None) -> dict:
        return self.get_report_information(options)

    def get_expanded_lines(
        self,
        options: dict,
        line_dict_id: str,
        groupby: str = "",
        expand_function_name: str | None = None,
        progress: dict | None = None,
        offset: int = 0,
        horizontal_split_side: str | None = None,
    ) -> list[dict]:
        self.ensure_one()
        self._check_report_read_access()
        resolved = self.get_options(options)
        handler = self._get_custom_handler()
        if expand_function_name and handler is not None and hasattr(handler, expand_function_name):
            rows = getattr(handler, expand_function_name)(
                self, resolved, line_dict_id, progress=progress, offset=offset
            )
            if (
                resolved.get("show_deferred_account_warning")
                and len(resolved.get("company_ids") or []) == 1
            ):
                self._attach_deferred_warning_popups(rows, resolved)
            return rows
        parts = parse_line_id(line_dict_id)
        rl_id = next(
            (rid for _mk, mn, rid in parts if mn == "account.report.line" and isinstance(rid, int)),
            None,
        )
        if rl_id:
            ln = self.env["account.report.line"].browse(rl_id).exists()
            if ln:
                gb = (
                    groupby
                    or ln.user_groupby
                    or ln.groupby
                    or self.user_groupby
                    or self.groupby
                    or "account_id"
                )
                rows = self._expand_declarative_line(
                    ln, line_dict_id, gb, resolved, offset=int(offset or 0)
                )
                self._append_growth_and_line_pct(rows, resolved)
                anns = self.get_annotations_from_client(resolved)
                st_map = self._get_account_status_map(resolved)
                for row in rows:
                    if row.get("model") and row.get("res_id"):
                        row["annotations"] = anns.get(f"{row['model']}:{row['res_id']}", [])
                        if row["model"] == "account.account" and resolved.get("allow_audit_status"):
                            row["audit_status"] = st_map.get(row["res_id"], "todo")
                if (
                    resolved.get("show_deferred_account_warning")
                    and len(resolved.get("company_ids") or []) == 1
                ):
                    self._attach_deferred_warning_popups(rows, resolved)
                return rows
        return []

    def dispatch_report_action(
        self, options: dict, action: str, action_param=None, force_exit_to_app: bool = False
    ) -> dict:
        self.ensure_one()
        self._check_report_read_access()
        if action == "export_file":
            return {
                "type": "ir_actions_account_report_download",
                "data": {
                    "model": self._name,
                    "options": json.dumps(options),
                    "file_generator": action_param,
                },
            }
        handler = self._get_custom_handler()
        if handler is not None and hasattr(handler, action):
            return getattr(handler, action)(self, options, action_param)
        if action == "open_account_code_items" and isinstance(action_param, dict):
            return self._execute_account_code_action(options, action_param)
        if action == "open_record":
            return self._dispatch_open_record(options, action_param)
        if hasattr(self, action):
            return getattr(self, action)(options)
        if action == "open_journal_items" and isinstance(action_param, dict):
            return {
                "type": "ir.actions.act_window",
                "name": self.env._("Journal Items"),
                "res_model": "account.move.line",
                "view_mode": "list,form",
                "views": [(False, "list"), (False, "form")],
                "domain": [
                    (
                        f"{action_param.get('model', 'account.account').split('.')[1]}_id",
                        "=",
                        action_param.get("res_id"),
                    )
                ],
            }
        if action == "open_journal_entry" and isinstance(action_param, dict):
            return {
                "type": "ir.actions.act_window",
                "res_model": "account.move",
                "res_id": int(action_param["move_id"]),
                "view_mode": "form",
                "views": [(False, "form")],
            }
        return {"type": "ir.actions.act_window_close"}

    def action_audit_cell(self, options: dict, params: dict) -> dict:
        self.ensure_one()
        self._check_report_read_access()
        resolved = self.get_options(options)
        if isinstance(params.get("domain"), list):
            dom = list(params["domain"]) + self._get_cash_basis_audit_domain(resolved)
            cell_ctx = self._audit_cell_context(params, resolved)
            return {
                "type": "ir.actions.act_window",
                "name": params.get("name") or self.env._("Journal Items"),
                "res_model": "account.move.line",
                "view_mode": "list,form",
                "views": [(False, "list"), (False, "form")],
                "domain": dom,
                "context": cell_ctx,
            }
        gkey = params.get("column_group_key")
        cg = next(
            (g for g in resolved["column_groups"] if g["key"] == gkey), resolved["column_groups"][0]
        )
        expr = (
            self.env["account.report.expression"]
            .browse(int(params.get("report_expression_id") or 0))
            .exists()
        )
        scope = expr.date_scope if expr else "strict_range"
        dom = self._base_aml_domain(resolved, cg, scope)
        if expr and expr.engine == "domain":
            dom.extend(ast.literal_eval((expr.formula or "[]").strip()))
        elif expr and expr.engine == "account_codes":
            acc_ids = self._account_ids_matching_expr(expr)
            dom.append(("account_id", "in", acc_ids or [-1]))
        elif expr and expr.engine == "tax_tags":
            raw = (expr.formula or "").strip()
            tags = self.env["account.account.tag"].search(
                [("applicability", "=", "taxes"), ("name", "in", [raw, f"+{raw}", f"-{raw}"])]
            )
            dom.append(("tax_tag_ids", "in", tags.ids or [-1]))
        if params.get("groupby_field") and params.get("groupby_id") is not None:
            dom.append((params["groupby_field"], "=", params["groupby_id"] or False))
        dom.extend(self._get_cash_basis_audit_domain(resolved))
        cell_ctx = self._audit_cell_context(params, resolved)
        return {
            "type": "ir.actions.act_window",
            "name": params.get("name") or (expr.report_line_id.name if expr else self.name),
            "res_model": "account.move.line",
            "view_mode": "list,form",
            "views": [(False, "list"), (False, "form")],
            "domain": dom,
            "context": cell_ctx,
        }

    def _audit_cell_context(self, params: dict, resolved: dict) -> dict:
        ctx = {}
        gkey = params.get("column_group_key")
        cg = next(
            (g for g in resolved.get("column_groups") or [] if g.get("key") == gkey), None
        )
        if cg and cg.get("date"):
            ctx["date_from"] = cg["date"].get("date_from")
            ctx["date_to"] = cg["date"].get("date_to")
            ctx["cta_date_to"] = cg["date"].get("date_to")
        for key in ("date_from", "date_to", "cta_date_to"):
            if params.get(key):
                ctx[key] = params[key]
        return ctx

    def _dispatch_open_record(self, options: dict, action_param) -> dict:
        if not isinstance(action_param, dict):
            return {"type": "ir.actions.act_window_close"}
        marker = str(action_param.get("groupby") or action_param.get("markup") or "")
        if "groupby account code" in marker.lower() or action_param.get("account_codes"):
            return self._execute_account_code_action(options, action_param)
        model = action_param.get("model")
        res_id = action_param.get("res_id")
        if not model or model not in self.env or not res_id:
            return {"type": "ir.actions.act_window_close"}
        rec = self.env[model].browse(int(res_id)).exists()
        if not rec:
            return {"type": "ir.actions.act_window_close"}
        return {
            "type": "ir.actions.act_window",
            "name": rec.display_name,
            "res_model": model,
            "res_id": rec.id,
            "view_mode": "form",
            "views": [(False, "form")],
        }

    @api.model
    def get_accrual_list_info(self, date=None) -> dict:
        target_date = fields.Date.to_date(date) if date else fields.Date.context_today(self)
        domain = self.env["account.move"]._get_active_accrual_domain(target_date)
        active = self.env["account.move"].search(domain)
        action = self.get_active_accrual_entries_action(target_date, moves=active)
        return {
            "date": fields.Date.to_string(target_date),
            "active_count": len(active),
            "active_ids": active.ids,
            "active_entries_action": action,
        }

    @api.model
    def get_active_accrual_entries_action(self, date=None, moves=None) -> dict:
        target_date = fields.Date.to_date(date) if date else fields.Date.context_today(self)
        if moves is None:
            domain = self.env["account.move"]._get_active_accrual_domain(target_date)
            moves = self.env["account.move"].search(domain)
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Active Accrual Entries"),
            "res_model": "account.move",
            "view_mode": "list,form",
            "views": [(False, "list"), (False, "form")],
            "domain": [("id", "in", moves.ids or [-1])],
            "context": {"create": False, "accrual_date": fields.Date.to_string(target_date)},
        }

    def _accrual(self, options: dict) -> dict:
        self.ensure_one()
        self._check_report_read_access()
        resolved = self.get_options(options)
        target_date = fields.Date.to_date(resolved["date"].get("date_to"))
        info = self.get_accrual_list_info(target_date)
        return {
            "options": resolved,
            "lines": self._generate_lines(resolved),
            "warnings": self._collect_warnings(resolved),
            "accrual_info": info,
            "active_entries_action": info["active_entries_action"],
        }

    def action_modify_manual_value(self, options: dict, params: dict) -> bool:
        self.ensure_one()
        if not self.env.user.has_group("account.group_account_user"):
            raise AccessError(
                self.env._("You need Accountant rights to edit manual report figures.")
            )
        resolved = self.get_options(options)
        new_val = float(params.get("value") or 0.0)
        if params.get("budget_id") and params.get("account_id"):
            bud = self.env["account.report.budget"].browse(int(params["budget_id"])).exists()
            acc_id = int(params["account_id"])
            d_from = fields.Date.to_date(resolved["date"]["date_from"])
            d_to = fields.Date.to_date(resolved["date"]["date_to"])
            item_env = self.env["account.report.budget.item"]
            existing = item_env.search(
                [
                    ("budget_id", "=", bud.id),
                    ("account_id", "=", acc_id),
                    ("date", ">=", d_from),
                    ("date", "<=", d_to),
                ],
                order="date asc, id asc",
            )
            if existing:
                other_sum = sum(existing[1:].mapped("amount"))
                existing[0].amount = new_val - other_sum
            else:
                item_env.create(
                    {"budget_id": bud.id, "account_id": acc_id, "date": d_from, "amount": new_val}
                )
            return True
        expr_id = int(params.get("report_expression_id") or 0)
        expr = self.env["account.report.expression"].browse(expr_id).exists()
        if not expr or expr.engine != "external":
            raise UserError(self.env._("Only external value or budget cells accept manual input."))
        target_date = fields.Date.to_date(params.get("date") or resolved["date"]["date_to"])
        comp_id = resolved["main_company_id"]
        ext_env = self.env["account.report.external.value"]
        existing = ext_env.search(
            [
                ("target_report_expression_id", "=", expr.id),
                ("company_id", "=", comp_id),
                ("date", "=", target_date),
            ],
            limit=1,
        )
        if existing:
            existing.value = new_val
        else:
            ext_env.create(
                {
                    "name": self.env._("Manual entry: %s", expr.report_line_id.name),
                    "value": new_val,
                    "date": target_date,
                    "target_report_expression_id": expr.id,
                    "company_id": comp_id,
                }
            )
        return True

    def action_quick_create_budget(self, name: str) -> dict:
        if not self.env.user.has_group("account.group_account_manager"):
            raise AccessError(
                self.env._("Only an Accounting Manager can create financial budgets.")
            )
        clean = (name or "").strip()
        if not clean:
            raise ValidationError(self.env._("Enter a budget name."))
        bud = self.env["account.report.budget"].create(
            {"name": clean, "company_id": self.env.company.id}
        )
        return {"id": bud.id, "name": bud.name}

    def action_post_line_annotation(
        self, model_name: str, res_id: int, body: str, annotation_date: str, is_note: bool = True
    ) -> dict:
        if not self.env.user.has_group("account.group_account_user"):
            raise AccessError(self.env._("You need Accountant rights to post report annotations."))
        if model_name not in ("account.account", "res.partner", "account.move") or not res_id:
            raise UserError(
                self.env._(
                    "Annotations can only be added to accounts, partners, or journal entries."
                )
            )
        text = (body or "").strip()
        if not text:
            raise ValidationError(self.env._("Annotation text cannot be empty."))
        rec = self.env[model_name].browse(int(res_id)).exists()
        subtype = "mail.mt_note" if is_note else "mail.mt_comment"
        msg = rec.message_post(
            body=text,
            message_type="comment",
            subtype_xmlid=subtype,
            account_reports_annotation_date=annotation_date if is_note else False,
        )
        return {"message_id": msg.id}

    def get_line_chatter_messages(self, model_name: str, res_id: int) -> list[dict]:
        if model_name not in ("account.account", "res.partner", "account.move") or not res_id:
            return []
        msgs = self.env["mail.message"].search(
            [
                ("model", "=", model_name),
                ("res_id", "=", int(res_id)),
                ("message_type", "in", ("comment", "notification")),
            ],
            order="date desc, id desc",
            limit=40,
        )
        anns = self.env["account.report.annotation"].sudo().search([("message_id", "in", msgs.ids)])
        ann_by_msg = {a.message_id.id: format_date(self.env, a.date) for a in anns}
        return [
            {
                "id": m.id,
                "author": m.author_id.display_name if m.author_id else "",
                "author_id": m.author_id.id or False,
                "date": m.date.strftime("%I:%M %p") if m.date else "",
                "day": format_date(self.env, m.date.date()) if m.date else "",
                "body": HTML_TAG_RE.sub(" ", m.body or "").strip(),
                "annotation_date": ann_by_msg.get(m.id, ""),
            }
            for m in msgs
            if (m.body or "").strip()
        ]

    def action_open_report_form(self, options=None) -> dict:
        rep = self.ensure_one() or self
        return {
            "type": "ir.actions.act_window",
            "name": rep.name,
            "res_model": "account.report",
            "res_id": rep.id,
            "view_mode": "form",
            "views": [(False, "form")],
        }

    def action_view_all_variants(self, options=None) -> dict:
        rep = self.ensure_one() or self
        root = rep.root_report_id or rep
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("%s Variants", root.name),
            "res_model": "account.report",
            "view_mode": "list,form",
            "views": [(False, "list"), (False, "form")],
            "context": {"active_test": False},
            "domain": [("root_report_id", "=", root.id)],
        }

    def action_display_inactive_sections(self, options=None) -> dict:
        return self.action_view_all_variants(options)

    def action_create_composite_report(self) -> dict:
        if not self.ids:
            raise UserError(self.env._("Select at least one report to combine."))
        comp_rep = self.create(
            {
                "name": self.env._("Composite Report (%s)", ", ".join(self.mapped("name")[:2])),
                "section_report_ids": [Command.set(self.ids)],
            }
        )
        return comp_rep.action_open_report_form()

    def _create_menu_item_for_report(self) -> dict:
        rep = self.ensure_one() or self
        action = self.env["ir.actions.client"].create(
            {"name": rep.name, "tag": "account_report", "context": str({"report_id": rep.id})}
        )
        parent = self.env.ref(
            "account.account_reports_legal_statements_menu", raise_if_not_found=False
        )
        self.env["ir.ui.menu"].create(
            {
                "name": rep.name,
                "parent_id": parent.id if parent else False,
                "action": f"ir.actions.client,{action.id}",
                "sequence": 90,
            }
        )
        return {"type": "ir.actions.client", "tag": "reload"}

    # ------------------------------------------------------------------
    # PDF, XLSX & Coverage export generation
    # ------------------------------------------------------------------

    def _compile_pdf_footnotes(self, lines: list[dict], annotations: dict) -> list[dict]:
        footnotes = []
        counter = 1
        for ln in lines:
            if not (ln.get("model") and ln.get("res_id")):
                continue
            entries = annotations.get(f"{ln['model']}:{ln['res_id']}") or []
            if not entries:
                continue
            nums = []
            for entry in entries:
                footnotes.append(
                    {"number": counter, "date": entry["date_formatted"], "text": entry["body"]}
                )
                nums.append(str(counter))
                counter += 1
            ln["footnote_refs"] = ", ".join(nums)
        return footnotes

    def _prepare_print_context(self, options: dict) -> dict:
        print_opts = {**options, "export_mode": "print"}
        info = self.get_report_information(print_opts)
        lines = info["lines"]
        footnotes = self._compile_pdf_footnotes(lines, info["annotations"])
        title = f"[Draft] {self.name}" if info["options"].get("all_entries") else self.name
        left_lines = [ln for ln in lines if ln.get("horizontal_split_side", "left") != "right"]
        right_lines = [ln for ln in lines if ln.get("horizontal_split_side") == "right"]
        handler = self._get_custom_handler()
        extra_sections = (
            handler._get_export_extra_sections(self, info["options"])
            if handler is not None and hasattr(handler, "_get_export_extra_sections")
            else []
        )
        company = self.env["res.company"].browse(info["options"]["main_company_id"])
        return {
            "report": self,
            "company": company,
            "company_logo_uri": _build_company_logo_uri(company),
            "options": info["options"],
            "report_title": title,
            "header_rows": info["column_headers_render_data"]["header_rows"],
            "columns": info["column_headers_render_data"]["columns"],
            "lines": lines,
            "split_mode": bool(info["options"].get("split_horizontally") and right_lines),
            "left_lines": left_lines,
            "right_lines": right_lines,
            "footnotes": footnotes,
            "extra_sections": extra_sections,
            "print_timestamp": fields.Datetime.now().strftime("%Y-%m-%d %H:%M"),
        }

    def export_to_pdf(self, options: dict) -> dict:
        self.ensure_one()
        self._check_report_read_access()
        ctx_data = self._prepare_print_context(options)
        landscape = len(ctx_data["columns"]) > 5 or ctx_data["split_mode"]
        xmlid = (
            "account_reports.action_report_account_pdf_landscape"
            if landscape
            else "account_reports.action_report_account_pdf"
        )
        pdf_action = self.env.ref(xmlid)
        pdf_bytes, _fmt = pdf_action.sudo()._render_qweb_pdf(
            pdf_action.id, res_ids=self.ids, data=ctx_data
        )
        stem = re.sub(r"[^A-Za-z0-9_-]+", "_", self.name or "report").strip("_").lower()
        return {"file_name": f"{stem}.pdf", "file_content": pdf_bytes, "file_type": "pdf"}

    def export_to_xlsx(self, options: dict) -> dict:
        self.ensure_one()
        self._check_report_read_access()
        ctx_data = self._prepare_print_context({**options, "export_mode": "file"})
        buf = io.BytesIO()
        wb = xlsxwriter.Workbook(buf, {"in_memory": True})
        sheet_name = re.sub(r"[\[\]:*?/\\]", "", self.name or "Report")[:31] or "Report"
        ws = wb.add_worksheet(sheet_name)
        neg_parens = ctx_data["options"].get("negative_format") == "parentheses"
        currency = ctx_data.get("company").currency_id
        decimals = currency.decimal_places if currency else 2

        def _num_format(dec: int) -> str:
            base = "#,##0" + ("." + "0" * dec if dec > 0 else "")
            if neg_parens:
                return f"{base};({base});{base}"
            return f"{base};-{base};{base}"

        fmt_cache = {}

        def _get_num_format(dec: int, bold: bool = False, bg: str | None = None,
                            top_bottom: bool = False):
            key = (dec, bold, bg, top_bottom)
            if key not in fmt_cache:
                props = {"num_format": _num_format(dec)}
                if bold:
                    props["bold"] = True
                if bg:
                    props["bg_color"] = bg
                if top_bottom:
                    props.update({"top": 1, "bottom": 1, "border_color": "#000000"})
                fmt_cache[key] = wb.add_format(props)
            return fmt_cache[key]

        title_fmt = wb.add_format({"bold": True, "font_size": 14})
        meta_fmt = wb.add_format({"font_size": 9, "font_color": "#555555"})
        hdr_fmt = wb.add_format(
            {
                "bold": True,
                "bg_color": "#E4E7EC",
                "border": 1,
                "border_color": "#000000",
                "align": "center",
            }
        )
        sec_fmt = wb.add_format({"bold": True, "bg_color": "#E4E7EC"})
        sec_num = _get_num_format(decimals, bold=True, bg="#E4E7EC")
        tot_fmt = wb.add_format(
            {"bold": True, "top": 1, "bottom": 1, "border_color": "#000000"}
        )
        tot_num = _get_num_format(decimals, bold=True, top_bottom=True)
        pct_fmt = wb.add_format({"num_format": "0.0%"})
        num_fmt = _get_num_format(decimals)
        text_fmt = wb.add_format({})
        date_fmt = wb.add_format({"num_format": "yyyy-mm-dd"})
        datetime_fmt = wb.add_format({"num_format": "yyyy-mm-dd hh:mm:ss"})

        def _parse_date_value(value, figure_type):
            if figure_type not in ("date", "datetime") and not hasattr(
                value, "year"
            ):
                return None
            if isinstance(value, datetime):
                return value
            if isinstance(value, date):
                return value
            if isinstance(value, str):
                raw_val = value.strip()
                try:
                    if figure_type == "datetime" or " " in raw_val:
                        return datetime.fromisoformat(raw_val)
                    return date.fromisoformat(raw_val)
                except ValueError:
                    return None
            return None

        ws.write(0, 0, ctx_data["report_title"], title_fmt)
        meta_line = (
            f"{ctx_data['company'].name} — {ctx_data['options']['date']['string']} "
            f"({ctx_data['options'].get('extra_options_label', '')})"
        )
        ws.write(1, 0, meta_line, meta_fmt)
        row_idx = 3
        columns = ctx_data["columns"]
        col_has_label = [False] * len(columns)
        for ln in ctx_data["lines"]:
            for c_i, cel in enumerate((ln.get("columns") or [])[: len(columns)]):
                if cel.get("cell_label"):
                    col_has_label[c_i] = True
        # Build expanded column mapping (label column inserted left of labelled columns).
        expanded_cols = []
        for c_i, col in enumerate(columns):
            if col_has_label[c_i]:
                expanded_cols.append({"kind": "label", "col_index": c_i, "name": ""})
            expanded_cols.append({"kind": "value", "col_index": c_i, "name": col.get("name") or ""})
        for hrow in ctx_data["header_rows"]:
            col_ptr = 1
            for hcell in hrow:
                span = int(hcell.get("colspan") or 1)
                merged_span = span
                base_idx = col_ptr - 1
                if 0 <= base_idx < len(col_has_label) and col_has_label[base_idx]:
                    merged_span += 1
                hname = hcell.get("name") or ""
                if hcell.get("is_growth") or options.get("analytic_coverage_comparison"):
                    hname = "%"
                if ctx_data["options"].get("has_growth_column") and hcell.get("is_growth"):
                    hname = "%"
                if merged_span > 1:
                    ws.merge_range(
                        row_idx,
                        col_ptr,
                        row_idx,
                        col_ptr + merged_span - 1,
                        hname,
                        hdr_fmt,
                    )
                else:
                    ws.write(row_idx, col_ptr, hname, hdr_fmt)
                col_ptr += span
            row_idx += 1
        ws.write(row_idx, 0, "", hdr_fmt)
        col_widths = [36]
        e_i = 1
        for c_i, col in enumerate(columns):
            lbl = col.get("name") or ""
            if col_has_label[c_i]:
                ws.write(row_idx, e_i, "", hdr_fmt)
                col_widths.append(10)
                e_i += 1
                ws.write(row_idx, e_i, lbl, hdr_fmt)
                col_widths.append(max(14, len(lbl) + 4))
                e_i += 1
            else:
                ws.write(row_idx, e_i, lbl, hdr_fmt)
                col_widths.append(max(14, len(lbl) + 4))
                e_i += 1
        row_idx += 1
        ws.freeze_panes(row_idx, 1)

        for ln in ctx_data["lines"]:
            indent = "  " * int(ln.get("level") or 0)
            label = f"{indent}{ln.get('name') or ''}"
            if ln.get("footnote_refs"):
                label = f"{label} [{ln['footnote_refs']}]"
            is_sec = bool(ln.get("is_section_bar"))
            is_tot = bool(ln.get("is_total"))
            ws.write(row_idx, 0, label, sec_fmt if is_sec else (tot_fmt if is_tot else text_fmt))
            col_widths[0] = min(68, max(col_widths[0], len(label) + 2))
            for ci_raw, cell in enumerate(ln.get("columns") or []):
                label_val = cell.get("cell_label")
                out_ci = 1 + ci_raw + sum(
                    1 for i in range(ci_raw) if i < len(col_has_label) and col_has_label[i]
                )
                if label_val:
                    ws.write(
                        row_idx,
                        out_ci,
                        label_val,
                        sec_fmt if is_sec else (tot_fmt if is_tot else text_fmt),
                    )
                    out_ci += 1
                ci = out_ci
                if ci >= len(col_widths):
                    col_widths.append(14)
                raw = cell.get("no_format")
                fig = cell.get("figure_type")
                if (
                    isinstance(raw, (int, float))
                    and not isinstance(raw, bool)
                    and fig not in ("string", "text", "date", "datetime", "boolean")
                ):
                    if fig == "percentage":
                        ws.write_number(row_idx, ci, float(raw) / 100.0, pct_fmt)
                    elif fig == "integer":
                        ws.write_number(
                            row_idx,
                            ci,
                            float(raw),
                            _get_num_format(
                                0,
                                bold=is_sec or is_tot,
                                bg="#E4E7EC" if is_sec else None,
                                top_bottom=is_tot,
                            ),
                        )
                    else:
                        ws.write_number(
                            row_idx,
                            ci,
                            float(raw),
                            sec_num
                            if is_sec
                            else (
                                tot_num
                                if is_tot
                                else _get_num_format(decimals)
                            ),
                        )
                else:
                    parsed_date = _parse_date_value(raw, fig)
                    if parsed_date is not None:
                        if isinstance(parsed_date, datetime):
                            ws.write_datetime(row_idx, ci, parsed_date, datetime_fmt)
                        else:
                            ws.write_datetime(row_idx, ci, parsed_date, date_fmt)
                    else:
                        ws.write(
                            row_idx,
                            ci,
                            cell.get("name") or "",
                            sec_fmt if is_sec else (tot_fmt if is_tot else text_fmt),
                        )
                col_widths[ci] = min(
                    32, max(col_widths[ci], len(str(cell.get("name") or "")) + 3)
                )
            row_idx += 1

        for sec in ctx_data["extra_sections"]:
            row_idx += 1
            ws.write(row_idx, 0, sec["title"], title_fmt)
            row_idx += 1
            for ci, h in enumerate(sec["headers"]):
                ws.write(row_idx, ci, h, hdr_fmt)
            row_idx += 1
            for srow in sec["rows"]:
                for ci, val in enumerate(srow):
                    if isinstance(val, (int, float)) and not isinstance(val, bool):
                        ws.write_number(row_idx, ci, float(val), num_fmt)
                    elif isinstance(val, (date, datetime)):
                        if isinstance(val, datetime):
                            ws.write_datetime(row_idx, ci, val, datetime_fmt)
                        else:
                            ws.write_datetime(row_idx, ci, val, date_fmt)
                    else:
                        ws.write(row_idx, ci, val or "", text_fmt)
                row_idx += 1

        if ctx_data["footnotes"]:
            row_idx += 1
            for fn in ctx_data["footnotes"]:
                ws.write(row_idx, 0, f"{fn['number']}. {fn['date']} - {fn['text']}", meta_fmt)
                row_idx += 1

        for ci, width in enumerate(col_widths):
            ws.set_column(ci, ci, width)
        wb.close()
        stem = re.sub(r"[^A-Za-z0-9_-]+", "_", self.name or "report").strip("_").lower()
        return {"file_name": f"{stem}.xlsx", "file_content": buf.getvalue(), "file_type": "xlsx"}

    def generate_csv_export(self, options: dict) -> dict:
        self.ensure_one()
        self._check_report_read_access()
        info = self.get_report_information({**options, "unfold_all": True})
        buf = io.StringIO()
        writer = csv.writer(buf)
        raw_cols = (info.get("options") or {}).get("columns") or info.get("column_subheaders") or []
        writer.writerow(
            [
                "Line",
                *[
                    c.get("name") or c.get("label") or c.get("expression_label") or ""
                    for c in raw_cols
                ],
            ]
        )
        for ln in info["lines"]:
            writer.writerow(
                [ln.get("name") or "", *[c.get("name") or "" for c in ln.get("columns") or []]]
            )
        stem = re.sub(r"[^A-Za-z0-9_-]+", "_", self.name or "report").strip("_").lower()
        return {
            "file_name": f"{stem}.csv",
            "file_content": buf.getvalue().encode("utf-8"),
            "file_type": "csv",
        }

    def export_accounts_coverage_xlsx(self, options: dict) -> dict:
        self.ensure_one()
        self._check_report_read_access()
        covered: dict[int, list[str]] = {}
        for ln in self.line_ids:
            for expr in ln.expression_ids:
                for aid in self._account_ids_matching_expr(expr):
                    covered.setdefault(aid, []).append(ln.name)
        accounts = self.env["account.account"].search(
            [("company_ids", "in", [self.env.company.id])], order="code asc"
        )
        errors = self._get_accounts_coverage_errors(accounts, covered)
        buf = io.BytesIO()
        wb = xlsxwriter.Workbook(buf, {"in_memory": True})
        ws = wb.add_worksheet("Coverage")
        bold = wb.add_format({"bold": True, "bg_color": "#E4E7EC"})
        for ci, h in enumerate(("Code", "Account", "Type", "Matched Report Lines")):
            ws.write(0, ci, h, bold)
        for ri, acc in enumerate(accounts, start=1):
            ws.write(ri, 0, acc.code or "")
            ws.write(ri, 1, acc.name or "")
            ws.write(ri, 2, acc.account_type or "")
            err = errors.get((acc.name or "", acc.id)) or errors.get(acc.id)
            ws.write(
                ri,
                3,
                ", ".join(dict.fromkeys(covered.get(acc.id, []))) or err or "UNMAPPED",
            )
        ws.set_column(0, 0, 14)
        ws.set_column(1, 1, 36)
        ws.set_column(2, 2, 22)
        ws.set_column(3, 3, 42)
        wb.close()
        return {
            "file_name": "accounts_coverage.xlsx",
            "file_content": buf.getvalue(),
            "file_type": "xlsx",
        }

    def _get_accounts_coverage_errors(self, accounts, covered: dict[int, list[str]]) -> dict:
        errors = {}
        for acc in accounts:
            if covered.get(acc.id):
                continue
            if not acc.code:
                errors[(acc.name or "", acc.id)] = "NON_REPORTED"
            else:
                errors[(acc.code or "", acc.id)] = "NON_REPORTED"
        return errors

    # ------------------------------------------------------------------
    # Scheduled jobs
    # ------------------------------------------------------------------

    @api.model
    def _cron_account_report_send(self, job_count: int = 20) -> int:
        queued = self.search([("send_and_print_values", "!=", False)], limit=job_count)
        processed = 0
        for rep in queued:
            payload = rep.send_and_print_values or {}
            partner_ids = payload.get("partner_ids") or []
            for pid in partner_ids:
                partner = self.env["res.partner"].browse(int(pid)).exists()
                if not partner or not partner.email:
                    continue
                p_opts = {**(payload.get("report_options") or {}), "partner_ids": [partner.id]}
                pdf = rep.export_to_pdf(p_opts)
                att = self.env["ir.attachment"].create(
                    {
                        "name": f"{partner.name}_{pdf['file_name']}",
                        "raw": pdf["file_content"],
                        "mimetype": "application/pdf",
                    }
                )
                self.env["mail.mail"].create(
                    {
                        "subject": payload.get("mail_subject") or rep.name,
                        "body_html": payload.get("mail_body") or f"<p>{rep.name}</p>",
                        "email_to": partner.email,
                        "attachment_ids": [Command.set(att.ids)],
                    }
                )
            rep.send_and_print_values = False
            processed += 1
        return processed

    def _get_snapshot_periods(self, comp):
        # Completed fiscal years up to the effective lock date (lock exceptions included).
        snap_env = self.env["account.report.snapshot"].sudo()
        now = fields.Datetime.now()
        soft_lock = snap_env._get_lock_date_for_all_users(
            comp, "fiscalyear_lock_date", now
        )
        hard_lock = comp.sudo().user_hard_lock_date
        locks = [d for d in (soft_lock, hard_lock) if d]
        if not locks:
            return []
        lock = max(locks)
        first_move = (
            self.env["account.move"]
            .sudo()
            .search(
                [("company_id", "=", comp.id), ("state", "=", "posted")],
                order="date asc, id asc",
                limit=1,
            )
        )
        anchor = first_move.date if first_move and first_move.date else lock
        fy = comp.compute_fiscalyear_dates(anchor)
        anchor = min(fy.get('date_from') or anchor, lock)
        periods = []
        for _guard in range(50):
            fy = comp.compute_fiscalyear_dates(anchor)
            fy_end = fy.get('date_to')
            if not fy_end or fy_end > lock:
                break
            periods.append((fy_end, fy.get('date_from') or anchor))
            anchor = fy_end + timedelta(days=1)
            if anchor > lock:
                break
        return periods

    @api.model
    def _cron_create_snapshots(self) -> int:
        reps = self.search([("enable_snapshots", "=", True)])
        self.env["account.report.snapshot"].sudo()._purge_outdated_engine_snapshots()
        created = 0
        for rep in reps:
            cids = rep.env.companies.ids or [rep.env.company.id]
            for cid in cids:
                comp = self.env["res.company"].browse(cid)
                with_comp = rep.with_company(comp).with_context(allowed_company_ids=[cid])
                if with_comp._snapshot_forbidden():
                    continue
                periods = with_comp._get_snapshot_periods(comp)
                if not periods:
                    continue
                mode = "range" if rep.filter_date_range else "single"
                for snap_date, date_from in periods:
                    previous = {
                        "date": {
                            "filter": "custom",
                            "mode": mode,
                            "date_from": fields.Date.to_string(date_from),
                            "date_to": fields.Date.to_string(snap_date),
                        }
                    }
                    opts = with_comp.with_company(comp).get_options(previous)
                    for cg in opts['column_groups']:
                        if not cg.get('is_budget'):
                            with_comp.with_company(comp)._compute_all_expression_values(opts, cg)
                            created += 1
                    for ln in with_comp.line_ids.filtered(
                        lambda line: line.foldability == 'always_unfolded'
                        and (line.groupby or line.user_groupby)
                    ):
                        gb = (ln.user_groupby or ln.groupby or '').split(',')[0].strip()
                        if not gb:
                            continue
                        with_comp.with_company(comp)._expand_declarative_line(
                            ln,
                            encode_line_id([(None, "account.report.line", ln.id)]),
                            gb,
                            opts,
                            budget_maps={},
                            offset=0,
                        )
                        created += 1
        return created

    @api.model
    def _cron_gc_snapshots(self) -> int:
        stale = self.env["account.report.snapshot"].sudo().search([("invalidated", "=", True)])
        count = len(stale)
        stale.unlink()
        return count

    def _snapshot_forbidden(self) -> bool:
        comps = self.env["res.company"].browse(self.env.companies.ids)
        return len(comps.currency_id) > 1

    def _get_snapshot_formulas_dict(self) -> dict:
        return {str(e.id): e.formula or "" for e in self.line_ids.expression_ids}

    def _get_snapshot_options_to_store(self, options: dict) -> dict:
        removed = set(self.env["account.report.snapshot"]._get_option_keys_to_remove_for_snapshot())
        return {k: v for k, v in (options or {}).items() if k not in removed}

    def _get_default_deferred_accounts(self, kind: str):
        comp = self.env.company
        if kind == "expense":
            acc = getattr(comp, "deferred_expense_account_id", False)
            if acc:
                return acc
            return self.env["account.account"].search(
                [("company_ids", "in", [comp.id]), ("account_type", "=", "asset_prepayments")],
                limit=1,
            )
        acc = getattr(comp, "deferred_revenue_account_id", False)
        if acc:
            return acc
        return self.env["account.account"].search(
            [("company_ids", "in", [comp.id]), ("code", "=", "2120")], limit=1
        )

    def _get_deferred_lines_without_deferral_entry_domain(
        self, options: dict, accounts, column_group_index: int | None = None
    ) -> list:
        if len(options.get("company_ids") or []) != 1:
            return [("id", "=", 0)]
        gidx = int(column_group_index or 0)
        cgs = [cg for cg in options.get("column_groups") or [] if not cg.get("is_budget")]
        cg = cgs[gidx] if gidx < len(cgs) else (cgs[0] if cgs else {})
        d_from, d_to = self._resolve_date_scope(cg.get("date") or options["date"], "strict_range")
        dom = [
            ("company_id", "in", options["company_ids"]),
            ("parent_state", "=", "posted"),
            ("account_id", "in", [a.id for a in accounts]),
            "|",
            ("move_id.deferral_type", "not in", ["original", "deferred", "recognition"]),
            ("move_id.deferral_type", "=", False),
            ("balance", "!=", 0.0),
        ]
        if d_from:
            dom.append(("date", ">=", d_from))
        if d_to:
            dom.append(("date", "<=", d_to))
        return dom

    def _has_deferred_lines_without_deferral_entry(
        self, options: dict, accounts, column_group_index: int | None = None
    ) -> bool:
        dom = self._get_deferred_lines_without_deferral_entry_domain(
            options, accounts, column_group_index
        )
        return bool(self.env["account.move.line"].search_count(dom))

    def open_deferred_lines_without_deferral_entry(self, options: dict, params: dict) -> dict:
        self.ensure_one()
        self._check_report_read_access()
        resolved = self.get_options(options)
        accounts = self.env["account.account"].browse(
            int(params.get("account_id") or 0)
        ).exists()
        if not accounts:
            accounts = self._get_default_deferred_accounts(params.get("kind") or "expense")
        dom = self._get_deferred_lines_without_deferral_entry_domain(
            resolved, accounts, params.get("column_group_index")
        )
        lines = self.env["account.move.line"].search(dom)
        moves = lines.mapped("move_id")
        if len(moves) == 1:
            return {
                "type": "ir.actions.act_window",
                "res_model": "account.move",
                "res_id": moves.id,
                "view_mode": "form",
                "views": [(False, "form")],
            }
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Journal Items without Deferral Entry"),
            "res_model": "account.move.line",
            "view_mode": "list,form",
            "views": [(False, "list"), (False, "form")],
            "domain": [("id", "in", lines.ids or [-1])],
            "context": {"create": False},
        }


class AccountReportDownloadAction(models.AbstractModel):
    _name = "ir_actions_account_report_download"
    _description = "Client Download Action for Accounting Reports"

    @api.model
    def get_download_url(self) -> str:
        return "/account_reports"


class ReportAccountPdf(models.AbstractModel):
    _name = "report.account_reports.pdf_export_main"
    _description = "QWeb PDF Renderer for Accounting Reports"

    @api.model
    def _get_report_values(self, docids, data=None) -> dict:
        payload = dict(data or {})
        reports = self.env["account.report"].browse(docids)
        payload.setdefault("report", reports[:1])
        payload.setdefault("company", self.env.company)
        payload.setdefault("company_logo_uri", _build_company_logo_uri(payload["company"]))
        return {
            **payload,
            "doc_ids": docids,
            "doc_model": "account.report",
            "docs": reports,
        }
