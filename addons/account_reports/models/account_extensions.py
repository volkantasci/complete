# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import ast
import re
from datetime import date

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

RETURN_PERIODICITY_CHOICES = [
    ("monthly", "Monthly"),
    ("2_months", "Every 2 Months"),
    ("trimester", "Quarterly"),
    ("4_months", "Every 4 Months"),
    ("semester", "Semi-Annually"),
    ("year", "Annually"),
    ("fiscalyear", "Fiscal Year"),
]

NEGATIVE_DISPLAY_CHOICES = [
    ("minus_before", "-100"),
    ("parentheses", "(100)"),
]

AUDIT_STATE_CHOICES = [
    ("todo", "To Review"),
    ("reviewed", "Reviewed"),
    ("supervised", "Supervised"),
    ("anomaly", "Anomaly"),
]

ACCT_CODE_TOKEN_RE = re.compile(r"^[+-]?(?:tag\([^()]+\)|[A-Za-z0-9._]+?(?:\([^()]+\))?[DC]?)$")
CROSS_REPORT_RE = re.compile(r"^cross_report\(\s*([A-Za-z0-9_.]+)(?:\s*,\s*([a-z_]+))?\s*\)$")
ALLOWED_DOMAIN_SUBFORMULAS = {
    "",
    "sum",
    "-sum",
    "sum_if_pos",
    "sum_if_neg",
    "-sum_if_pos",
    "-sum_if_neg",
    "count_rows",
}
ALLOWED_DATE_SCOPES = {
    "strict_range",
    "from_beginning",
    "from_fiscalyear",
    "to_beginning_of_fiscalyear",
    "to_beginning_of_period",
    "previous_return_period",
}


def validate_account_codes_formula(raw_formula: str) -> None:
    compact = (raw_formula or "").replace(" ", "")
    if not compact:
        raise ValueError("empty account-code formula")
    idx = 0
    depth = 0
    tokens = []
    start = 0
    while idx < len(compact):
        ch = compact[idx]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth < 0:
                raise ValueError("unmatched closing parenthesis")
        elif ch in "+-" and depth == 0 and idx > start:
            tokens.append(compact[start:idx])
            start = idx
        idx += 1
    if depth != 0:
        raise ValueError("unclosed parenthesis")
    tokens.append(compact[start:])
    for tok in tokens:
        cleaned = tok.replace("\\(", "(")
        if not ACCT_CODE_TOKEN_RE.match(cleaned):
            raise ValueError(f"invalid token '{tok}'")


def validate_aggregation_formula(raw_formula: str) -> None:
    text = (raw_formula or "").strip()
    if not text:
        raise ValueError("empty aggregation formula")
    if text == "sum_children":
        return
    tree = ast.parse(text, mode="eval")
    allowed = (
        ast.Expression,
        ast.BinOp,
        ast.UnaryOp,
        ast.Add,
        ast.Sub,
        ast.Mult,
        ast.Div,
        ast.UAdd,
        ast.USub,
        ast.Constant,
        ast.Name,
        ast.Attribute,
        ast.Load,
        ast.Call,
    )
    for node in ast.walk(tree):
        if not isinstance(node, allowed):
            raise ValueError(f"unsupported operator '{type(node).__name__}'")
        if isinstance(node, ast.Call):
            fn_name = node.func.id if isinstance(node.func, ast.Name) else ""
            if fn_name not in ("min", "max", "abs", "round", "NDays"):
                raise ValueError(f"unsupported helper '{fn_name}'")


class AccountAuditExtension(models.Model):
    _inherit = "account.account"

    @api.model
    @api.readonly
    def name_search(self, name="", domain=None, operator="ilike", limit=100):
        if name:
            return super().name_search(name, domain, operator, limit)
        ctx = self.env.context
        allowed_types = ctx.get("name_search_account_type")
        if isinstance(allowed_types, str):
            allowed_types = [allowed_types]
        extra_dom = []
        if allowed_types:
            extra_dom.append(("account_type", "in", list(allowed_types)))
        if ctx.get("non_trade"):
            extra_dom.append(("non_trade", "=", True))
        if not extra_dom:
            return super().name_search(name, domain, operator, limit)
        search_dom = list(domain or []) + extra_dom
        records = self.search(search_dom, limit=limit)
        return [(rec.id, rec.display_name) for rec in records]

    exclude_provision_currency_ids = fields.Many2many(
        "res.currency",
        "account_reval_excl_currency_rel",
        "account_id",
        "currency_id",
        "Excluded Currencies",
    )
    budget_item_ids = fields.One2many("account.report.budget.item", "account_id", "Budget Items")
    account_status = fields.One2many(
        "account.audit.account.status", "account_id", "Working File Statuses"
    )
    audit_currency_id = fields.Many2one(
        "res.currency", "Audit Currency", compute="_compute_audit_figures"
    )
    audit_debit = fields.Monetary(
        "Debit", compute="_compute_audit_figures", currency_field="audit_currency_id"
    )
    audit_credit = fields.Monetary(
        "Credit", compute="_compute_audit_figures", currency_field="audit_currency_id"
    )
    audit_balance = fields.Monetary(
        "Balance", compute="_compute_audit_figures", currency_field="audit_currency_id"
    )
    audit_balance_show_warning = fields.Boolean("Balance Warning", compute="_compute_audit_figures")
    audit_previous_balance = fields.Monetary(
        "Balance (N-1)", compute="_compute_audit_figures", currency_field="audit_currency_id"
    )
    audit_previous_balance_show_warning = fields.Boolean(
        "Prior Balance Warning", compute="_compute_audit_figures"
    )
    audit_var_n_1 = fields.Monetary(
        "Variance (N-1)", compute="_compute_audit_figures", currency_field="audit_currency_id"
    )
    audit_var_percentage = fields.Float("Variance (%)", compute="_compute_audit_figures")
    audit_status = fields.Selection(
        AUDIT_STATE_CHOICES,
        "Audit Status",
        compute="_compute_audit_status",
        inverse="_inverse_audit_status",
        search="_search_audit_status",
    )
    last_message = fields.Char("Last Message", compute="_compute_last_message")
    audit_has_entries = fields.Boolean(
        "Has Audit Entries",
        compute="_compute_audit_has_entries",
        search="_search_audit_has_entries",
    )

    def _compute_audit_has_entries(self) -> None:
        audit_ret = self._active_audit_return()
        today = fields.Date.context_today(self)
        d_to = audit_ret.date_to if audit_ret else today
        domain = [
            ("account_id", "in", self.ids),
            ("company_id", "in", self.env.companies.ids),
            ("parent_state", "=", "posted"),
            ("date", "<=", d_to),
        ]
        rows = self.env["account.move.line"]._read_group(domain, ["account_id"])
        with_entries = {r[0].id for r in rows if r[0]}
        for acc in self:
            acc.audit_has_entries = acc.id in with_entries

    def _search_audit_has_entries(self, operator, value):
        want = bool(value) if operator in ("=", "") else not bool(value)
        audit_ret = self._active_audit_return()
        today = fields.Date.context_today(self)
        d_to = audit_ret.date_to if audit_ret else today
        groups = self.env["account.move.line"]._read_group(
            [
                ("company_id", "in", self.env.companies.ids),
                ("parent_state", "=", "posted"),
                ("date", "<=", d_to),
            ],
            ["account_id"],
        )
        ids = [r[0].id for r in groups if r[0]]
        return [("id", "in" if want else "not in", ids or [-1])]

    def _active_audit_return(self):
        ret_id = self.env.context.get("active_audit_id") or self.env.context.get("return_id")
        if ret_id:
            return self.env["account.return"].browse(int(ret_id)).exists()
        return self.env["account.return"].search(
            [("return_type_category", "=", "audit"), ("company_id", "=", self.env.company.id)],
            order="date_to desc, id desc",
            limit=1,
        )

    def _compute_audit_figures(self) -> None:
        audit_ret = self._active_audit_return()
        today = fields.Date.context_today(self)
        d_from = audit_ret.date_from if audit_ret else date(today.year, 1, 1)
        d_to = audit_ret.date_to if audit_ret else today
        prev_from = date(d_from.year - 1, d_from.month, min(d_from.day, 28))
        prev_to = date(d_to.year - 1, d_to.month, min(d_to.day, 28))
        aml = self.env["account.move.line"]
        cids = self.env.companies.ids
        cur_rows = aml._read_group(
            [
                ("account_id", "in", self.ids),
                ("company_id", "in", cids),
                ("parent_state", "=", "posted"),
                ("date", ">=", d_from),
                ("date", "<=", d_to),
            ],
            ["account_id"],
            ["debit:sum", "credit:sum", "balance:sum"],
        )
        prev_rows = aml._read_group(
            [
                ("account_id", "in", self.ids),
                ("company_id", "in", cids),
                ("parent_state", "=", "posted"),
                ("date", ">=", prev_from),
                ("date", "<=", prev_to),
            ],
            ["account_id"],
            ["balance:sum"],
        )
        cur_map = {acc.id: (dr or 0.0, cr or 0.0, bal or 0.0) for acc, dr, cr, bal in cur_rows}
        prev_map = {acc.id: (bal or 0.0) for acc, bal in prev_rows}
        for acc in self:
            dr, cr, bal = cur_map.get(acc.id, (0.0, 0.0, 0.0))
            pbal = prev_map.get(acc.id, 0.0)
            diff = bal - pbal
            acc.audit_currency_id = self.env.company.currency_id
            acc.audit_debit = dr
            acc.audit_credit = cr
            acc.audit_balance = bal
            acc.audit_balance_show_warning = False
            acc.audit_previous_balance = pbal
            acc.audit_previous_balance_show_warning = False
            acc.audit_var_n_1 = diff
            acc.audit_var_percentage = (diff / abs(pbal)) if abs(pbal) > 1e-9 else 0.0

    def _compute_audit_status(self) -> None:
        audit_ret = self._active_audit_return()
        status_map = {}
        if audit_ret and self.ids:
            recs = self.env["account.audit.account.status"].search(
                [("audit_id", "=", audit_ret.id), ("account_id", "in", self.ids)]
            )
            status_map = {r.account_id.id: r.status for r in recs}
        for acc in self:
            acc.audit_status = status_map.get(acc.id, "todo")

    def _inverse_audit_status(self) -> None:
        audit_ret = self._active_audit_return()
        if not audit_ret:
            return
        status_env = self.env["account.audit.account.status"]
        for acc in self:
            val = acc.audit_status or "todo"
            if val == "supervised" and not self.env.user.has_group("account.group_account_manager"):
                raise AccessError(
                    self.env._("Only an Accounting Manager can mark balances as Supervised.")
                )
            existing = status_env.search(
                [("audit_id", "=", audit_ret.id), ("account_id", "=", acc.id)], limit=1
            )
            if existing:
                existing.status = val
            else:
                status_env.create({"audit_id": audit_ret.id, "account_id": acc.id, "status": val})

    def _search_audit_status(self, operator, value):
        audit_ret = self._active_audit_return()
        if not audit_ret:
            return []
        vals = value if isinstance(value, (list, tuple)) else [value]
        recs = self.env["account.audit.account.status"].search(
            [("audit_id", "=", audit_ret.id), ("status", "in", vals)]
        )
        matched_ids = set(recs.mapped("account_id").ids)
        if "todo" in vals:
            non_todo = (
                self.env["account.audit.account.status"]
                .search([("audit_id", "=", audit_ret.id), ("status", "!=", "todo")])
                .mapped("account_id")
                .ids
            )
            if operator in ("=", "in"):
                return [("id", "not in", non_todo)]
            return [("id", "in", non_todo)]
        if operator in ("!=", "not in"):
            return [("id", "not in", list(matched_ids))]
        return [("id", "in", list(matched_ids))]

    def _compute_last_message(self) -> None:
        if not self.ids:
            return
        msgs = (
            self.env["mail.message"]
            .sudo()
            .search(
                [
                    ("model", "=", "account.account"),
                    ("res_id", "in", self.ids),
                    ("message_type", "in", ("comment", "notification")),
                ],
                order="date desc, id desc",
            )
        )
        latest = {}
        tag_re = re.compile(r"<[^>]+>")
        for msg in msgs:
            if msg.res_id not in latest and msg.body:
                plain = tag_re.sub(" ", msg.body).strip()
                if plain:
                    latest[msg.res_id] = plain[:120]
        for acc in self:
            acc.last_message = latest.get(acc.id, "")

    def action_audit_open_move_lines(self) -> dict:
        acc = self.ensure_one() or self
        return {
            "type": "ir.actions.act_window",
            "name": acc.display_name,
            "res_model": "account.move.line",
            "view_mode": "list,form",
            "views": [(False, "list"), (False, "form")],
            "domain": [("account_id", "=", acc.id), ("parent_state", "=", "posted")],
        }


class JournalReturnExtension(models.Model):
    _inherit = "account.journal"

    is_tax_return_journal = fields.Boolean("Tax Return Journal")

    def _get_return_notification_recipients(self, company=None):
        self.ensure_one()
        company = company or self.company_id
        return self.env["account.return"]._get_return_notification_users(company)


class AccountLockExceptionReportsExtension(models.Model):
    _inherit = "account.lock_exception"

    @api.model_create_multi
    def create(self, vals_list):
        exceptions = super().create(vals_list)
        exceptions.filtered(
            lambda e: e.lock_date_field in ("tax_lock_date", "fiscalyear_lock_date")
        )._garbage_collect_report_snapshots_for_lock_exception()
        return exceptions

    def write(self, vals):
        res = super().write(vals)
        if self.ids and (
            "lock_date" in vals
            or "lock_date_field" in vals
            or "active" in vals
            or "company_id" in vals
            or "end_datetime" in vals
        ):
            self._garbage_collect_report_snapshots_for_lock_exception()
        return res

    def unlink(self):
        snapshots = self._collect_report_snapshots_for_lock_exception()
        res = super().unlink()
        if snapshots:
            snapshots.unlink()
            self._trigger_report_snapshot_creation()
        return res

    def _get_impacted_snapshot_domain(self) -> list:
        self.ensure_one()
        comp = self.company_id
        branch_ids = (
            self.env["res.company"].sudo().search([("id", "child_of", comp.id)]).ids
        )
        dom = [("company_id", "in", branch_ids)]
        if self.lock_date:
            dom.append(("date", ">", self.lock_date))
        if self.lock_date_field == "tax_lock_date":
            report = self.env.ref("account.generic_tax_report", raise_if_not_found=False)
            if report:
                root = report.root_report_id or report
                dom.extend(
                    [
                        "|",
                        ("report_id", "in", [root.id, report.id]),
                        ("report_id.root_report_id", "in", [root.id, report.id]),
                    ]
                )
        else:
            report = self.env.ref("account.generic_tax_report", raise_if_not_found=False)
            if report:
                root = report.root_report_id or report
                dom.extend(
                    [
                        "|",
                        "&",
                        ("report_id", "not in", [root.id, report.id]),
                        ("report_id.root_report_id", "=", False),
                        "&",
                        ("report_id", "not in", [root.id, report.id]),
                        ("report_id.root_report_id", "not in", [root.id, report.id]),
                    ]
                )
        return dom

    def _collect_report_snapshots_for_lock_exception(self):
        snap_env = self.env["account.report.snapshot"].sudo()
        snaps = snap_env
        for exc in self:
            if exc.lock_date_field not in ("tax_lock_date", "fiscalyear_lock_date"):
                continue
            snaps |= snap_env.search(exc._get_impacted_snapshot_domain())
        return snaps

    def _garbage_collect_report_snapshots_for_lock_exception(self) -> None:
        for exc in self:
            if exc.lock_date_field not in ("tax_lock_date", "fiscalyear_lock_date"):
                continue
            snap_env = self.env["account.report.snapshot"].sudo()
            snap_env.search(exc._get_impacted_snapshot_domain()).unlink()
            self._trigger_report_snapshot_creation()

    @api.model
    def _trigger_report_snapshot_creation(self, at=None) -> None:
        cron = self.env.ref("account_reports.cron_ar_create_snapshots", raise_if_not_found=False)
        if cron:
            cron.sudo().write({"active": True})
            cron.sudo()._trigger(at=at)


class AccountMergeWizardReportsExtension(models.TransientModel):
    _name = "account.merge.wizard"
    _inherit = ["account.merge.wizard"]

    @api.model
    def _action_merge(self, accounts):
        snap_env = self.env["account.report.snapshot"].sudo()
        snap_env._acquire_snapshot_lock()
        res = super()._action_merge(accounts)
        company_ids = accounts.sudo().company_ids.ids
        snaps = snap_env.search([("company_id", "in", company_ids)])
        if snaps:
            snaps.unlink()
            self.env["account.lock_exception"]._trigger_report_snapshot_creation()
        return res


class PartnerMergeWizardReportsExtension(models.TransientModel):
    _name = "base.partner.merge.automatic.wizard"
    _inherit = ["base.partner.merge.automatic.wizard"]

    def _merge(self, partner_ids, dst_partner=None, extra_checks=True):
        snap_env = self.env["account.report.snapshot"].sudo()
        snap_env._acquire_snapshot_lock()
        res = super()._merge(partner_ids, dst_partner=dst_partner, extra_checks=extra_checks)
        snaps = snap_env.search([("groupby", "ilike", "partner")])
        snaps.unlink()
        self.env["account.lock_exception"]._trigger_report_snapshot_creation()
        return res


class MoveReturnExtension(models.Model):
    _inherit = "account.move"

    closing_return_id = fields.Many2one(
        "account.return", "Closing Return", ondelete="set null", index=True
    )
    is_deferral_entry = fields.Boolean("Is a Deferral Entry", index=True)
    deferral_type = fields.Selection(
        [
            ("original", "Deferral Original"),
            ("deferred", "Deferred Entry"),
            ("recognition", "Deferred Recognition"),
        ],
        string="Deferral Type",
        index=True,
    )
    deferral_origin_move_id = fields.Many2one(
        "account.move", "Deferral Origin Move", ondelete="set null", index=True
    )

    def _is_deferral_original(self) -> bool:
        return self.deferral_type == "original"

    def _invalidate_report_snapshots(self) -> None:
        cids = self.mapped("company_id").ids
        if cids:
            self.env["account.report.snapshot"].sudo().search(
                [("company_id", "in", cids), ("invalidated", "=", False)]
            ).write({"invalidated": True})

    def write(self, vals):
        res = super().write(vals)
        watched = {"state", "date", "line_ids", "journal_id", "currency_id"}
        if watched.intersection(vals):
            self._invalidate_report_snapshots()
        return res

    def _post(self, soft=True):
        posted = super()._post(soft=soft)
        posted._invalidate_report_snapshots()
        return posted


class MoveLineReportExtension(models.Model):
    _inherit = "account.move.line"

    deferred_start_date = fields.Date("Start Date", index="btree_not_null")
    deferred_end_date = fields.Date("End Date", index="btree_not_null")
    deferral_move_ids = fields.Many2many(
        "account.move",
        "account_move_line_deferral_rel",
        "line_id",
        "move_id",
        string="Generated Deferral Moves",
    )
    cta_date_to = fields.Date("CTA Date")
    exclude_bank_lines = fields.Boolean(
        "Exclude Bank Lines", store=False, search="_search_exclude_bank_lines"
    )
    analytic_coverage = fields.Float("Analytic Coverage", compute="_compute_analytic_coverage")
    cta_value = fields.Monetary(
        "CTA Value", compute="_compute_cta_value", currency_field="company_currency_id"
    )

    def _get_deferral_deductible_balance(self) -> float:
        self.ensure_one()
        deductible = self.deductible_percentage if self.deductible_percentage is not None else 1.0
        comp_currency = self.company_id.currency_id
        if deductible >= 1.0:
            return self.balance
        non_deductible = round(self.balance * (1.0 - deductible), comp_currency.decimal_places)
        return self.balance - non_deductible

    def _search_exclude_bank_lines(self, operator, value):
        vals = set(value) if isinstance(value, (list, tuple, set)) else {bool(value)}
        if vals == {True, False}:
            return []
        exclude = (True in vals) if operator in ("=", "in") else (False in vals)
        return [("journal_id.type", "not in", ("bank", "cash"))] if exclude else []

    def _compute_analytic_coverage(self) -> None:
        for line in self:
            dist = line.analytic_distribution or {}
            line.analytic_coverage = sum(float(v or 0.0) for v in dist.values())
    @api.depends_context("date_from", "date_to", "cta_date_to")
    def _compute_cta_value(self) -> None:
        for line in self:
            line.cta_value = 0.0


class AnalyticLineReportExtension(models.Model):
    _inherit = "account.analytic.line"

    analytic_coverage = fields.Float("Analytic Coverage", compute="_compute_analytic_coverage")

    def _compute_analytic_coverage(self) -> None:
        for line in self:
            line.analytic_coverage = (
                line.move_line_id.analytic_coverage if line.move_line_id else 100.0
            )


class CompanyReportsExtension(models.Model):
    _inherit = "res.company"

    totals_below_sections = fields.Boolean("Add Totals Below Sections", default=True)
    account_reports_negative_format = fields.Selection(
        NEGATIVE_DISPLAY_CHOICES, "Negative Amount Display", default="minus_before", required=True
    )
    account_return_periodicity = fields.Selection(
        RETURN_PERIODICITY_CHOICES, "Return Periodicity", default="monthly", required=True
    )
    account_return_reminder_day = fields.Integer("Return Reminder Days", default=7, required=True)
    account_tax_return_journal_id = fields.Many2one(
        "account.journal", "Tax Return Journal", domain=[("type", "=", "general")]
    )
    account_revaluation_journal_id = fields.Many2one(
        "account.journal", "Revaluation Journal", domain=[("type", "=", "general")]
    )
    account_revaluation_expense_provision_account_id = fields.Many2one(
        "account.account", "Revaluation Expense Account"
    )
    account_revaluation_income_provision_account_id = fields.Many2one(
        "account.account", "Revaluation Income Account"
    )
    deferred_expense_account_id = fields.Many2one("account.account", "Deferred Expense Account")
    deferred_revenue_account_id = fields.Many2one("account.account", "Deferred Revenue Account")
    account_tax_unit_ids = fields.Many2many(
        "account.tax.unit", "account_tax_unit_company_rel", "company_id", "tax_unit_id", "Tax Units"
    )
    account_representative_id = fields.Many2one("res.partner", "Tax Representative")
    account_display_representative_field = fields.Boolean(
        "Display Tax Representative", compute="_compute_display_representative"
    )
    account_last_return_cron_refresh = fields.Datetime("Last Return Refresh")

    def _compute_display_representative(self) -> None:
        for comp in self:
            comp.account_display_representative_field = bool(
                comp.account_representative_id or comp.vat
            )

    def write(self, vals):
        res = super().write(vals)
        lock_fields = {"fiscalyear_lock_date", "hard_lock_date", "tax_lock_date"}
        if lock_fields.intersection(vals):
            self._garbage_collect_report_snapshots_for_company_locks()
        return res

    def _garbage_collect_report_snapshots_for_company_locks(self) -> None:
        snap_env = self.env["account.report.snapshot"].sudo()
        snap_env._acquire_snapshot_lock()
        tax_root = self.env.ref("account.generic_tax_report", raise_if_not_found=False)
        tax_root_id = (tax_root.root_report_id or tax_root).id if tax_root else False
        min_date = fields.Date.from_string("1900-01-01")
        for comp in self:
            branch_ids = self.env["res.company"].search([("id", "child_of", comp.id)]).ids
            fiscal_lock = max(
                comp._get_user_lock_date("fiscalyear_lock_date") or min_date,
                comp.sudo().user_hard_lock_date or min_date,
            )
            tax_lock = comp._get_user_lock_date("tax_lock_date") or min_date
            non_tax_dom = [("company_id", "in", branch_ids), ("date", ">", fiscal_lock)]
            tax_dom = [("company_id", "in", branch_ids), ("date", ">", tax_lock)]
            if tax_root_id:
                non_tax_dom.extend(
                    [
                        "|",
                        "&",
                        ("report_id", "not in", [tax_root_id]),
                        ("report_id.root_report_id", "=", False),
                        "&",
                        ("report_id", "not in", [tax_root_id]),
                        ("report_id.root_report_id", "not in", [tax_root_id]),
                    ]
                )
                tax_dom.extend(
                    [
                        "|",
                        ("report_id", "=", tax_root_id),
                        ("report_id.root_report_id", "=", tax_root_id),
                    ]
                )
            to_delete = snap_env.search(non_tax_dom) | snap_env.search(tax_dom)
            if to_delete:
                to_delete.unlink()
                self.env["account.lock_exception"]._trigger_report_snapshot_creation()


class ConfigSettingsReportsExtension(models.TransientModel):
    _inherit = "res.config.settings"

    totals_below_sections = fields.Boolean(
        related="company_id.totals_below_sections",
        readonly=False,
        string="Add totals below sections",
    )
    account_reports_negative_format = fields.Selection(
        related="company_id.account_reports_negative_format",
        readonly=False,
        string="Negative amount display",
    )
    account_return_periodicity = fields.Selection(
        related="company_id.account_return_periodicity", readonly=False, string="Periodicity"
    )
    account_return_reminder_day = fields.Integer(
        related="company_id.account_return_reminder_day", readonly=False, string="Deadline (days)"
    )
    account_tax_return_journal_id = fields.Many2one(
        related="company_id.account_tax_return_journal_id", readonly=False, string="Journal"
    )

    def action_open_return_types(self) -> dict:
        return self.env["ir.actions.actions"]._for_xml_id(
            "account_reports.action_view_account_return_types"
        )

    def action_download_inalterability_report(self) -> dict:
        action = self.env.ref("account.action_account_moves_all", raise_if_not_found=False)
        if action:
            return action.read()[0]
        return {"type": "ir.actions.act_window_close"}


class PartnerReportsExtension(models.Model):
    _inherit = "res.partner"

    account_represented_company_ids = fields.One2many(
        "res.company", "account_representative_id", "Represented Companies"
    )

    def set_commercial_partner_main(self):
        self.ensure_one()
        if not self.has_vat:
            raise UserError(
                self.env._(
                    "A partner must have a Tax ID before it can be set as main."
                )
            )
        duplicates = self.search(
            [
                ("id", "!=", self.id),
                ("vat", "=", self.vat),
                ("parent_id", "=", False),
            ]
        )
        if duplicates:
            duplicates.write({"parent_id": self.id})
        return duplicates


class FinancialYearOpeningExtension(models.TransientModel):
    _inherit = "account.financial.year.op"

    account_return_periodicity = fields.Selection(
        related="company_id.account_return_periodicity", readonly=False
    )
    account_return_reminder_day = fields.Integer(
        related="company_id.account_return_reminder_day", readonly=False
    )
    account_tax_return_journal_id = fields.Many2one(
        related="company_id.account_tax_return_journal_id", readonly=False
    )
    vat_label = fields.Char("Tax Label", compute="_compute_vat_labels")
    account_return_periodicity_label = fields.Char(
        "Periodicity Label", compute="_compute_vat_labels"
    )

    @api.depends("company_id")
    def _compute_vat_labels(self) -> None:
        for wiz in self:
            lbl = wiz.company_id.country_id.vat_label if wiz.company_id.country_id else "Tax"
            wiz.vat_label = lbl or "Tax"
            wiz.account_return_periodicity_label = self.env._(
                "%s Return Periodicity", wiz.vat_label
            )


class MailComposeAnnotationExtension(models.TransientModel):
    _inherit = "mail.compose.message"

    account_reports_annotation_date = fields.Date("Report Annotation Date")

    def _action_send_mail(self, auto_commit=False):
        ann_date = self.account_reports_annotation_date if len(self) == 1 else False
        ctx = dict(self.env.context)
        if ann_date:
            ctx["account_reports_annotation_date"] = fields.Date.to_string(ann_date)
        return super(MailComposeAnnotationExtension, self.with_context(ctx))._action_send_mail(
            auto_commit=auto_commit
        )


class MailScheduledAnnotationExtension(models.Model):
    _inherit = "mail.scheduled.message"

    account_reports_annotation_date = fields.Date("Report Annotation Date")


class MailThreadAnnotationExtension(models.AbstractModel):
    _inherit = "mail.thread"

    def message_post(self, **kwargs):
        ann_date = kwargs.pop("account_reports_annotation_date", None) or self.env.context.get(
            "account_reports_annotation_date"
        )
        msg = super().message_post(**kwargs)
        if ann_date and msg:
            parsed = fields.Date.to_date(ann_date)
            if parsed:
                self.env["account.report.annotation"].create({"message_id": msg.id, "date": parsed})
        return msg


class ExternalValueLockExtension(models.Model):
    _inherit = "account.report.external.value"

    def _assert_unlocked_period(self, check_date, company) -> None:
        target = fields.Date.to_date(check_date)
        if not target or not company:
            return
        blocking = []
        for field_name, label in (
            ("hard_lock_date", "Hard Lock Date"),
            ("fiscalyear_lock_date", "Global Lock Date"),
            ("tax_lock_date", "Tax Return Lock Date"),
        ):
            lock_val = company[field_name]
            if lock_val and target <= lock_val:
                blocking.append(f"{label} ({lock_val})")
        if blocking:
            raise ValidationError(
                self.env._(
                    "Manual report value on %(dt)s cannot be modified on or before: %(locks)s.",
                    dt=target,
                    locks=", ".join(blocking),
                )
            )

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.context.get("skip_external_value_lock_check"):
            for vals in vals_list:
                comp = self.env["res.company"].browse(vals.get("company_id") or self.env.company.id)
                self._assert_unlocked_period(vals.get("date"), comp)
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.context.get("skip_external_value_lock_check"):
            for rec in self:
                comp = (
                    self.env["res.company"].browse(vals["company_id"])
                    if vals.get("company_id")
                    else rec.company_id
                )
                self._assert_unlocked_period(rec.date, comp)
                if vals.get("date"):
                    self._assert_unlocked_period(vals["date"], comp)
        return super().write(vals)

    def unlink(self):
        if not self.env.context.get("skip_external_value_lock_check"):
            for rec in self:
                self._assert_unlocked_period(rec.date, rec.company_id)
        return super().unlink()


class ReportExpressionValidationExtension(models.Model):
    _inherit = "account.report.expression"

    def _preserve_reference_target(self, vals: dict) -> dict:
        if vals.get("model_id") and vals.get("formula") and not vals.get("subformula"):
            raw_formula = str(vals["formula"]).strip()
            if raw_formula and raw_formula not in self.env:
                return {**vals, "subformula": raw_formula}
        return vals

    def _trigger_snapshot_creation_for_expressions(self) -> None:
        reports = self.report_line_id.report_id
        reports |= reports.mapped("root_report_id")
        if not reports.filtered(lambda r: r.enable_snapshots):
            return
        cron = self.env.ref(
            "account_reports.cron_ar_create_snapshots", raise_if_not_found=False
        )
        if cron:
            cron.sudo()._trigger()

    @api.model_create_multi
    def create(self, vals_list):
        prepared = [
            self._preserve_reference_target(v) if v.get("engine") == "reference" else v
            for v in vals_list
        ]
        records = super().create(prepared)
        records._trigger_snapshot_creation_for_expressions()
        return records

    def write(self, vals):
        if "model_id" in vals and "formula" in vals and "subformula" not in vals:
            if vals.get("engine") == "reference" or any(r.engine == "reference" for r in self):
                vals = self._preserve_reference_target(vals)
        res = super().write(vals)
        self._trigger_snapshot_creation_for_expressions()
        return res

    @api.constrains("engine", "formula", "subformula")
    def _check_ar_expression_syntax(self) -> None:
        for expr in self:
            line_lbl = expr.report_line_id.name or expr.report_line_id.code or "?"
            sub = (expr.subformula or "").strip()
            try:
                if expr.engine == "domain":
                    parsed = ast.literal_eval((expr.formula or "").strip())
                    if not isinstance(parsed, list):
                        raise ValueError("domain must be a list")
                    if sub not in ALLOWED_DOMAIN_SUBFORMULAS:
                        raise ValueError(f"unknown domain subformula '{sub}'")
                elif expr.engine == "account_codes":
                    validate_account_codes_formula(expr.formula)
                elif expr.engine == "aggregation":
                    validate_aggregation_formula(expr.formula)
                    if sub.startswith("cross_report("):
                        match = CROSS_REPORT_RE.match(sub)
                        if not match:
                            raise ValueError(f"malformed cross_report clause '{sub}'")
                        scope_arg = match.group(2)
                        if scope_arg and scope_arg not in ALLOWED_DATE_SCOPES:
                            raise ValueError(f"invalid cross_report scope '{scope_arg}'")
            except (ValueError, SyntaxError) as exc:
                raise ValidationError(
                    self.env._(
                        "Invalid formula on line '%(line)s' (expression '%(lbl)s'): %(detail)s",
                        line=line_lbl,
                        lbl=expr.label,
                        detail=exc,
                    )
                ) from exc
