# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from calendar import monthrange
from datetime import date, timedelta

from odoo import Command, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools.safe_eval import safe_eval

from .account_extensions import AUDIT_STATE_CHOICES, RETURN_PERIODICITY_CHOICES

WORKFLOW_TRACKS = [
    ("generic_state_review", "Reviewed"),
    ("generic_state_review_submit", "Reviewed, Submitted"),
    ("generic_state_tax_report", "Reviewed, Submitted, Paid"),
    ("generic_state_only_pay", "Paid"),
]

WORKFLOW_STEPS_MAP = {
    "generic_state_review": [("new", "New"), ("reviewed", "Reviewed")],
    "generic_state_review_submit": [
        ("new", "New"),
        ("reviewed", "Reviewed"),
        ("submitted", "Submitted"),
    ],
    "generic_state_tax_report": [
        ("new", "New"),
        ("reviewed", "Reviewed"),
        ("submitted", "Submitted"),
        ("paid", "Paid"),
    ],
    "generic_state_only_pay": [("new", "New"), ("paid", "Paid")],
}

PERIOD_MONTHS = {
    "monthly": 1,
    "2_months": 2,
    "trimester": 3,
    "4_months": 4,
    "semester": 6,
    "year": 12,
    "fiscalyear": 12,
}


def compute_return_period(ref_date: date, periodicity: str, company) -> tuple[date, date]:
    if periodicity == "fiscalyear":
        fy = company.compute_fiscalyear_dates(ref_date)
        return fy["date_from"], fy["date_to"]
    span = PERIOD_MONTHS.get(periodicity, 1)
    start_month = ((ref_date.month - 1) // span) * span + 1
    end_month = start_month + span - 1
    last_day = monthrange(ref_date.year, end_month)[1]
    return date(ref_date.year, start_month, 1), date(ref_date.year, end_month, last_day)


class ReturnAuditCycle(models.Model):
    _name = "account.return.audit.cycle"
    _description = "Audit Working File Cycle"
    _order = "id asc"

    name = fields.Char("Cycle", required=True, translate=True)
    code = fields.Char("Code", required=True, index=True)


class ReturnType(models.Model):
    _name = "account.return.type"
    _description = "Accounting Return Type"
    _inherit = ["mail.thread"]
    _order = "name asc, id asc"

    name = fields.Char("Name", required=True, translate=True, tracking=True)
    category = fields.Selection(
        [("account_return", "Accounting Return"), ("audit", "Audit Working File")],
        "Category",
        default="account_return",
        required=True,
    )
    active_fallback = fields.Boolean("Default Active", default=True)
    active_selection = fields.Selection(
        [("True", "True"), ("False", "False")], "Active Override", company_dependent=True
    )
    active = fields.Boolean(
        "Active", compute="_compute_active", inverse="_inverse_active", search="_search_active"
    )
    report_id = fields.Many2one("account.report", "Report")
    is_tax_return_type = fields.Boolean("Tax Return")
    is_ec_sales_list_return_type = fields.Boolean("EC Sales List Return")
    auto_generate = fields.Boolean("Auto-Generate", default=True)
    country_id = fields.Many2one("res.country", "Country")
    default_deadline_periodicity = fields.Selection(
        RETURN_PERIODICITY_CHOICES, "Default Periodicity", default="monthly"
    )
    default_deadline_days_delay = fields.Integer("Deadline Offset (Days)", default=7)
    payment_partner_id = fields.Many2one("res.partner", "Tax Authority Partner")
    payment_partner_bank_id = fields.Many2one("res.partner.bank", "Recipient Bank Account")
    tax_payable_account_id = fields.Many2one("account.account", "Tax Payable Account")
    tax_receivable_account_id = fields.Many2one("account.account", "Tax Receivable Account")
    tax_closing_rounding_profit_account_id = fields.Many2one(
        "account.account", "Rounding Profit Account"
    )
    tax_closing_rounding_loss_account_id = fields.Many2one(
        "account.account", "Rounding Loss Account"
    )
    states_workflow = fields.Selection(
        WORKFLOW_TRACKS, "Workflow", default="generic_state_tax_report"
    )
    company_tax_payable_account_id = fields.Many2one(
        "account.account", "Company Tax Payable Account"
    )
    company_tax_receivable_account_id = fields.Many2one(
        "account.account", "Company Tax Receivable Account"
    )
    advance_tax_payment_account_id = fields.Many2one(
        "account.account", "Advance Tax Payment Account"
    )
    company_advance_tax_payment_account_id = fields.Many2one(
        "account.account", "Company Advance Tax Payment Account"
    )

    @api.depends("active_fallback", "active_selection")
    def _compute_active(self) -> None:
        for rec in self:
            if rec.active_selection in ("True", "False"):
                rec.active = rec.active_selection == "True"
            else:
                rec.active = bool(rec.active_fallback)

    def _inverse_active(self) -> None:
        for rec in self:
            rec.active_selection = "True" if rec.active else "False"

    def _search_active(self, operator, value):
        vals = set(value) if isinstance(value, (list, tuple, set)) else {bool(value)}
        if vals == {True, False}:
            return []
        want = (True in vals) if operator in ("=", "in") else (False in vals)
        if want:
            return [
                "|",
                ("active_selection", "=", "True"),
                "&",
                ("active_selection", "=", False),
                ("active_fallback", "=", True),
            ]
        return [
            "|",
            ("active_selection", "=", "False"),
            "&",
            ("active_selection", "=", False),
            ("active_fallback", "=", False),
        ]

    def write(self, vals):
        res = super().write(vals)
        if "active" in vals or "active_selection" in vals or "active_fallback" in vals:
            for rec in self:
                self.env["account.return"].sudo()._refresh_for_return_type(rec)
        return res


class ReturnCheckTemplate(models.Model):
    _name = "account.return.check.template"
    _description = "Accounting Return Check Template"
    _order = "cycle_id asc, id asc"

    name = fields.Char("Title", required=True, translate=True)
    code = fields.Char("Code", required=True, index=True)
    return_type = fields.Many2one("account.return.type", "Return Type")
    country_ids = fields.Many2many("res.country", string="Countries")
    cycle_id = fields.Many2one("account.return.audit.cycle", "Audit Cycle")
    type = fields.Selection(
        [("check", "Check"), ("file", "File")], "Check Kind", default="check", required=True
    )
    action_id = fields.Many2one("ir.actions.actions", "Target Action")
    additional_action_domain = fields.Char("Extra Domain", default="[]")
    additional_action_context = fields.Char("Extra Context", default="{}")
    additional_action_params = fields.Json("Extra Parameters")
    activity_type = fields.Many2one("mail.activity.type", "Activity Type")
    description = fields.Text("Description", translate=True)
    model = fields.Char("Target Model")
    domain = fields.Char("Count Domain", default="[]")


class AccountingReturn(models.Model):
    _name = "account.return"
    _description = "Accounting Return & Audit Working File"
    _inherit = ["mail.thread.main.attachment", "mail.activity.mixin"]
    _order = "date_to desc, id desc"

    active = fields.Boolean("Active", default=True)
    name = fields.Char("Name", required=True, tracking=True)
    date_from = fields.Date("Start Date", required=True, tracking=True)
    date_to = fields.Date("End Date", required=True, tracking=True)
    date_deadline = fields.Date("Deadline", tracking=True)
    date_submission = fields.Date("Submission Date", tracking=True)
    days_to_deadline = fields.Integer("Days to Deadline", compute="_compute_days_to_deadline")
    type_id = fields.Many2one("account.return.type", "Return Type", required=True, tracking=True)
    return_type_category = fields.Selection(related="type_id.category", store=True, readonly=True)
    states_workflow = fields.Selection(related="type_id.states_workflow", readonly=True)
    generic_state_tax_report = fields.Selection(
        [("new", "New"), ("reviewed", "Reviewed"), ("submitted", "Submitted"), ("paid", "Paid")],
        default="new",
        tracking=True,
    )
    generic_state_review_submit = fields.Selection(
        [("new", "New"), ("reviewed", "Reviewed"), ("submitted", "Submitted")],
        default="new",
        tracking=True,
    )
    generic_state_review = fields.Selection(
        [("new", "New"), ("reviewed", "Reviewed")], default="new", tracking=True
    )
    generic_state_only_pay = fields.Selection(
        [("new", "New"), ("paid", "Paid")], default="new", tracking=True
    )
    state = fields.Selection(
        [("new", "New"), ("reviewed", "Reviewed"), ("submitted", "Submitted"), ("paid", "Paid")],
        "Status",
        compute="_compute_state",
        inverse="_inverse_state",
        store=True,
    )
    next_state = fields.Char("Next Step", compute="_compute_workflow_meta")
    visible_states = fields.Json("Visible Steps", compute="_compute_workflow_meta")
    is_completed = fields.Boolean("Completed", compute="_compute_is_completed", store=True)
    company_id = fields.Many2one(
        "res.company", "Company", required=True, default=lambda s: s.env.company, index=True
    )
    company_ids = fields.Many2many(
        "res.company",
        "account_return_company_rel",
        "return_id",
        "company_id",
        "Companies",
        compute="_compute_company_ids",
        store=True,
        readonly=False,
    )
    tax_unit_id = fields.Many2one("account.tax.unit", "Tax Unit")
    check_ids = fields.One2many("account.return.check", "return_id", "Checks")
    unresolved_check_count = fields.Integer("Pending Checks", compute="_compute_check_counts")
    resolved_check_count = fields.Integer("Resolved Checks", compute="_compute_check_counts")
    check_count = fields.Integer("Total Checks", compute="_compute_check_counts")
    cycle_ids = fields.Many2many("account.return.audit.cycle", string="Cycles", tracking=True)
    audit_status = fields.Selection(
        [("ongoing", "Ongoing"), ("paused", "Paused"), ("done", "Done")],
        "Audit State",
        default="ongoing",
        tracking=True,
    )
    audit_balances_count = fields.Integer("Total Balances", compute="_compute_audit_balance_counts")
    audit_balances_completed_count = fields.Integer(
        "Completed Balances", compute="_compute_audit_balance_counts"
    )
    period_amount_to_pay = fields.Monetary(
        "Period Tax Balance", currency_field="amount_to_pay_currency_id"
    )
    total_amount_to_pay = fields.Monetary("Total Due", currency_field="amount_to_pay_currency_id")
    amount_to_pay_currency_id = fields.Many2one(related="company_id.currency_id", readonly=True)
    closing_move_ids = fields.One2many("account.move", "closing_return_id", "Closing Entries")
    is_main_company_active = fields.Boolean(
        "Main Company Active", compute="_compute_main_company_active"
    )
    balances_progress_label = fields.Char(compute="_compute_progress_labels")
    checks_progress_label = fields.Char(compute="_compute_progress_labels")
    balances_progress_pct = fields.Float(compute="_compute_progress_labels")
    checks_progress_pct = fields.Float(compute="_compute_progress_labels")

    @api.depends("company_id", "tax_unit_id", "tax_unit_id.company_ids")
    def _compute_company_ids(self) -> None:
        for rec in self:
            if rec.tax_unit_id and rec.tax_unit_id.company_ids:
                rec.company_ids = rec.tax_unit_id.company_ids
            elif rec.company_id:
                rec.company_ids = rec.company_id

    @api.depends("company_id", "tax_unit_id.main_company_id")
    def _compute_main_company_active(self) -> None:
        allowed = set(self.env.companies.ids)
        for rec in self:
            main = rec.tax_unit_id.main_company_id if rec.tax_unit_id else rec.company_id
            rec.is_main_company_active = bool(main and main.id in allowed)

    @api.depends("date_deadline")
    def _compute_days_to_deadline(self) -> None:
        today = fields.Date.context_today(self)
        for rec in self:
            rec.days_to_deadline = (rec.date_deadline - today).days if rec.date_deadline else 0

    @api.depends(
        "type_id.states_workflow",
        "generic_state_tax_report",
        "generic_state_review_submit",
        "generic_state_review",
        "generic_state_only_pay",
    )
    def _compute_state(self) -> None:
        for rec in self:
            wf = rec.type_id.states_workflow
            rec.state = (rec[wf] or "new") if wf else "new"

    def _inverse_state(self) -> None:
        for rec in self:
            wf = rec.type_id.states_workflow
            if not wf:
                continue
            valid = {code for code, _lbl in WORKFLOW_STEPS_MAP.get(wf, [])}
            rec[wf] = rec.state if rec.state in valid else "new"

    @api.depends("type_id.states_workflow", "state")
    def _compute_workflow_meta(self) -> None:
        for rec in self:
            wf = rec.type_id.states_workflow
            if not wf:
                rec.next_state = False
                rec.visible_states = []
                continue
            steps = WORKFLOW_STEPS_MAP.get(wf, [])
            codes = [c for c, _l in steps]
            cur_idx = codes.index(rec.state) if rec.state in codes else -1
            rec.next_state = codes[cur_idx + 1] if cur_idx + 1 < len(codes) else False
            rec.visible_states = [
                {"code": c, "label": lbl, "done": idx <= cur_idx, "active": idx == cur_idx}
                for idx, (c, lbl) in enumerate(steps)
                if c != "new"
            ]

    @api.depends("type_id.states_workflow", "state")
    def _compute_is_completed(self) -> None:
        for rec in self:
            wf = rec.type_id.states_workflow
            steps = WORKFLOW_STEPS_MAP.get(wf, []) if wf else []
            terminal = steps[-1][0] if steps else False
            rec.is_completed = bool(terminal and rec.state == terminal)

    @api.model
    def _is_period_matching(self, return_type, date_from) -> bool:
        if not return_type or not date_from:
            return False
        return True

    @api.depends("check_ids.result")
    def _compute_check_counts(self) -> None:
        for rec in self:
            total = len(rec.check_ids)
            resolved = len(rec.check_ids.filtered(lambda c: c.result in ("reviewed", "supervised")))
            rec.check_count = total
            rec.resolved_check_count = resolved
            rec.unresolved_check_count = total - resolved

    def _compute_audit_balance_counts(self) -> None:
        status_env = self.env["account.audit.account.status"]
        aml_env = self.env["account.move.line"]
        for rec in self:
            if rec.return_type_category != "audit":
                rec.audit_balances_count = 0
                rec.audit_balances_completed_count = 0
                continue
            groups = aml_env._read_group(
                [
                    ("company_id", "in", rec.company_ids.ids or [rec.company_id.id]),
                    ("parent_state", "=", "posted"),
                    ("date", "<=", rec.date_to),
                ],
                ["account_id"],
            )
            acc_ids = [g[0].id for g in groups if g[0]]
            rec.audit_balances_count = len(acc_ids)
            rec.audit_balances_completed_count = (
                status_env.search_count(
                    [
                        ("audit_id", "=", rec.id),
                        ("account_id", "in", acc_ids),
                        ("status", "in", ("reviewed", "supervised")),
                    ]
                )
                if acc_ids
                else 0
            )

    @api.depends(
        "audit_balances_count",
        "audit_balances_completed_count",
        "check_count",
        "resolved_check_count",
    )
    def _compute_progress_labels(self) -> None:
        for rec in self:
            bc, bt = rec.audit_balances_completed_count, rec.audit_balances_count
            cc, ct = rec.resolved_check_count, rec.check_count
            rec.balances_progress_label = f"{bc} / {bt}"
            rec.checks_progress_label = f"{cc} / {ct}"
            rec.balances_progress_pct = (100.0 * bc / bt) if bt else 0.0
            rec.checks_progress_pct = (100.0 * cc / ct) if ct else 0.0

    def _assert_main_company_active(self) -> None:
        for rec in self:
            if not rec.is_main_company_active:
                raise UserError(
                    self.env._(
                        "Switch to the return's main company (%s) before performing this action.",
                        rec.company_id.display_name,
                    )
                )

    def refresh_checks(self) -> bool:
        tpl_env = self.env["account.return.check.template"]
        chk_env = self.env["account.return.check"]
        for rec in self:
            if not rec.date_to:
                rec.write({"date_deadline": False})
                continue
            dom = ["|", ("return_type", "=", False), ("return_type", "=", rec.type_id.id)]
            if rec.return_type_category == "audit" and rec.cycle_ids:
                dom = [*dom, ("cycle_id", "in", rec.cycle_ids.ids)]
            elif rec.return_type_category == "account_return":
                dom = [*dom, ("cycle_id", "=", False)]
            templates = tpl_env.search(dom)
            existing_by_code = {c.code: c for c in rec.check_ids if c.code}
            cids = rec.company_ids.ids or [rec.company_id.id]
            for tpl in templates:
                if tpl.country_ids and rec.company_id.country_id not in tpl.country_ids:
                    continue
                cnt = 0
                act_dict = False
                if tpl.model and tpl.model in self.env:
                    eval_ctx = {
                        "date_from": fields.Date.to_string(rec.date_from),
                        "date_to": fields.Date.to_string(rec.date_to),
                        "company_ids": cids,
                    }
                    try:
                        search_dom = safe_eval(tpl.domain or "[]", eval_ctx)
                    except Exception:
                        search_dom = []
                    if isinstance(search_dom, list):
                        model_obj = self.env[tpl.model]
                        if "company_id" in model_obj._fields:
                            search_dom = [*search_dom, ("company_id", "in", cids)]
                        cnt = model_obj.search_count(search_dom)
                        act_dict = {
                            "type": "ir.actions.act_window",
                            "name": tpl.name,
                            "res_model": tpl.model,
                            "view_mode": "list,form",
                            "views": [(False, "list"), (False, "form")],
                            "domain": search_dom,
                        }
                vals = {
                    "name": tpl.name,
                    "type": tpl.type,
                    "message": tpl.description or "",
                    "cycle_id": tpl.cycle_id.id or False,
                    "records_count": cnt,
                    "records_model": tpl.model or False,
                    "action": act_dict,
                }
                if tpl.code in existing_by_code:
                    existing_by_code[tpl.code].write(vals)
                else:
                    chk_env.create(
                        {"return_id": rec.id, "template_id": tpl.id, "code": tpl.code, **vals}
                    )
            rec.with_context(mail_notrack=True).write({"date_deadline": rec.date_deadline})
        return True

    @api.model
    def _refresh_for_return_type(self, rtype) -> None:
        returns = self.sudo().search([("type_id", "=", rtype.id)])
        if not rtype.active:
            returns.unlink()
            return
        for rec in returns:
            rec.refresh_checks()
        comp_ids = list(set(returns.mapped("company_id").ids)) or self.env.companies.ids
        self.sudo()._generate_or_refresh_for_companies(self.env["res.company"].browse(comp_ids))

    def _create_tax_closing_entry(self):
        rec = self.ensure_one() or self
        comp = rec.company_id
        journal = (
            comp.account_tax_return_journal_id
            or self.env["account.journal"].search(
                [("company_id", "=", comp.id), ("is_tax_return_journal", "=", True)], limit=1
            )
            or self.env["account.journal"].search(
                [("company_id", "=", comp.id), ("type", "=", "general")], order="id asc", limit=1
            )
        )
        if not journal:
            raise UserError(
                self.env._(
                    "Configure a miscellaneous Tax Return journal for %s.", comp.display_name
                )
            )
        cids = rec.company_ids.ids or [comp.id]
        tax_lines = self.env["account.move.line"].search(
            [
                ("company_id", "in", cids),
                ("parent_state", "=", "posted"),
                ("date", ">=", rec.date_from),
                ("date", "<=", rec.date_to),
                ("tax_line_id", "!=", False),
            ]
        )
        by_account = {}
        for tl in tax_lines:
            by_account[tl.account_id] = by_account.get(tl.account_id, 0.0) + tl.balance
        move_lines = []
        net_balance = 0.0
        for acc, bal in by_account.items():
            if comp.currency_id.is_zero(bal):
                continue
            counter = -bal
            net_balance += bal
            move_lines.append(
                Command.create(
                    {
                        "name": self.env._("Tax closing: %s", acc.display_name),
                        "account_id": acc.id,
                        "debit": counter if counter > 0 else 0.0,
                        "credit": -counter if counter < 0 else 0.0,
                    }
                )
            )
        payable_acc = rec.type_id.tax_payable_account_id or self.env["account.account"].search(
            [("company_ids", "in", [comp.id]), ("account_type", "=", "liability_current")], limit=1
        )
        receivable_acc = rec.type_id.tax_receivable_account_id or self.env[
            "account.account"
        ].search(
            [("company_ids", "in", [comp.id]), ("account_type", "=", "asset_current")], limit=1
        )
        if move_lines and not comp.currency_id.is_zero(net_balance):
            if net_balance < 0:
                settle_acc = payable_acc
                dr, cr = 0.0, -net_balance
            else:
                settle_acc = receivable_acc
                dr, cr = net_balance, 0.0
            if not settle_acc:
                raise UserError(
                    self.env._(
                        "Configure tax payable and receivable accounts on return type '%s'.",
                        rec.type_id.name,
                    )
                )
            move_lines.append(
                Command.create(
                    {
                        "name": self.env._("Net tax settlement (%s)", rec.name),
                        "account_id": settle_acc.id,
                        "debit": dr,
                        "credit": cr,
                    }
                )
            )
        closing = (
            self.env["account.move"]
            .with_company(comp)
            .create(
                {
                    "move_type": "entry",
                    "journal_id": journal.id,
                    "date": rec.date_to,
                    "ref": self.env._("Tax Closing — %s", rec.name),
                    "company_id": comp.id,
                    "closing_return_id": rec.id,
                    "line_ids": move_lines,
                }
            )
        )
        if move_lines:
            closing.action_post()
        due = -net_balance if net_balance < 0 else 0.0
        rec.write({"period_amount_to_pay": due, "total_amount_to_pay": due})
        self._apply_report_carryovers()
        if not comp.tax_lock_date or rec.date_to > comp.tax_lock_date:
            comp.sudo().write({"tax_lock_date": rec.date_to})
        return closing

    def _apply_report_carryovers(self) -> None:
        rec = self.ensure_one() or self
        report = rec.type_id.report_id
        if not report:
            return
        reports = [report]
        if report.section_report_ids:
            reports.extend(report.section_report_ids.sorted(lambda r: (r.sequence, r.id)))
        next_day = rec.date_to + timedelta(days=1)
        ext_env = self.env["account.report.external.value"].with_context(
            skip_external_value_lock_check=True
        )
        for section in reports:
            carry_exprs = section.line_ids.expression_ids.filtered(lambda e: e.carryover_target)
            if not carry_exprs:
                continue
            opts = section.get_options(
                {
                    "date": {
                        "mode": "range",
                        "filter": "custom",
                        "date_from": str(rec.date_from),
                        "date_to": str(rec.date_to),
                    },
                    "selected_section_id": section.id,
                }
            )
            totals, _ns, _carry = section._compute_all_expression_values(
                opts, opts["column_groups"][0]
            )
            target_reports = [section, report]
            for expr in carry_exprs:
                val = totals.get(expr.id, 0.0)
                if not val:
                    continue
                target_expr = (
                    expr._get_carryover_target_expression({})
                    if hasattr(expr, "_get_carryover_target_expression")
                    else False
                )
                if not target_expr and "." in (expr.carryover_target or ""):
                    lcode, elabel = expr.carryover_target.split(".", 1)
                    for trep in target_reports:
                        target_expr = trep.line_ids.filtered(
                            lambda ln, lc=lcode: ln.code == lc
                        ).expression_ids.filtered(lambda e, el=elabel: e.label == el)[:1]
                        if target_expr:
                            break
                if target_expr:
                    ext_env.create(
                        {
                            "name": self.env._("Carryover from %s", rec.name),
                            "value": val,
                            "date": next_day,
                            "target_report_expression_id": target_expr.id,
                            "company_id": rec.company_id.id,
                            "carryover_origin_report_line_id": expr.report_line_id.id,
                            "carryover_origin_expression_label": expr.label,
                        }
                    )

    def action_validate(self) -> bool:
        self._assert_main_company_active()
        for rec in self:
            if rec.type_id.is_tax_return_type and not rec.closing_move_ids.filtered(
                lambda m: m.state == "posted"
            ):
                rec._create_tax_closing_entry()
            rec.state = "reviewed"
            if rec.return_type_category == "audit":
                rec.audit_status = "done"
            rec.message_post(body=self.env._("Return validated and marked as Reviewed."))
            rec._notify_return_recipients(
                subject=self.env._("Tax Return Validated: %s", rec.name),
                body=self.env._(
                    "<p>Tax return <strong>%s</strong> has been validated.</p>", rec.name
                ),
            )
        return True

    def action_submit(self) -> dict:
        self._assert_main_company_active()
        if self.env.context.get("direct_submit"):
            self.write({"state": "submitted", "date_submission": fields.Date.context_today(self)})
            return {"type": "ir.actions.act_window_close"}
        rec = self.ensure_one() or self
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Submit Return"),
            "res_model": "account.return.submission.wizard",
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "new",
            "context": {"default_return_id": rec.id},
        }

    def action_pay(self) -> dict:
        self._assert_main_company_active()
        rec = self.ensure_one() or self
        if self.env.context.get("direct_pay"):
            rec.state = "paid"
            return {"type": "ir.actions.act_window_close"}
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Pay Return"),
            "res_model": "account.return.payment.wizard",
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "new",
            "context": {
                "default_return_id": rec.id,
                "default_company_id": rec.company_id.id,
                "default_partner_id": rec.type_id.payment_partner_id.id or False,
                "default_partner_bank_id": rec.type_id.payment_partner_bank_id.id or False,
                "default_amount_to_pay": rec.total_amount_to_pay,
                "default_vat_balance": rec.period_amount_to_pay,
                "default_communication": rec.name,
            },
        }

    def action_mark_completed(self) -> bool:
        for rec in self:
            wf = rec.type_id.states_workflow or "generic_state_tax_report"
            rec.state = WORKFLOW_STEPS_MAP[wf][-1][0]
            if rec.return_type_category == "audit":
                rec.audit_status = "done"
        return True

    def action_mark_uncompleted(self) -> bool:
        for rec in self:
            rec.state = "new"
            if rec.return_type_category == "audit":
                rec.audit_status = "ongoing"
        return True

    def action_reset_tax_return_common(self) -> bool:
        if not self.env.user.has_group("account.group_account_manager"):
            raise AccessError(self.env._("Only an Accounting Manager may reset a return."))
        self._assert_main_company_active()
        for rec in self:
            for mv in rec.closing_move_ids:
                if mv.state == "draft":
                    mv.unlink()
                elif mv.state == "posted":
                    mv.button_draft()
                    mv.button_cancel()
            rec.write({"state": "new", "date_submission": False})
            if rec.return_type_category == "audit":
                rec.audit_status = "ongoing"
            rec.message_post(body=self.env._("Return reset to New by Accounting Manager."))
        return True

    def action_view_entry(self) -> dict:
        rec = self.ensure_one() or self
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Closing Entries"),
            "res_model": "account.move",
            "view_mode": "list,form",
            "views": [(False, "list"), (False, "form")],
            "domain": [("id", "in", rec.closing_move_ids.ids)],
        }

    def action_open_report(self) -> dict:
        rec = self.ensure_one() or self
        report = rec.type_id.report_id or self.env.ref(
            "account.generic_tax_report", raise_if_not_found=False
        )
        allowed = sorted(set((rec.company_ids or rec.company_id).ids))
        return {
            "type": "ir.actions.client",
            "name": report.name if report else rec.name,
            "tag": "account_report",
            "context": {
                "report_id": report.id if report else False,
                "return_id": rec.id,
                "allowed_company_ids": allowed,
            },
            "params": {
                "report_id": report.id if report else False,
                "options": {
                    "date": {
                        "mode": "range",
                        "filter": "custom",
                        "date_from": str(rec.date_from),
                        "date_to": str(rec.date_to),
                    },
                    "return_id": rec.id,
                    "selected_section_id": report.id if report else False,
                },
            },
        }

    def action_open_account_return(self) -> dict:
        rec = self.ensure_one() or self
        rec.refresh_checks()
        return {
            "type": "ir.actions.act_window",
            "name": rec.name,
            "res_model": "account.return",
            "res_id": rec.id,
            "view_mode": "form",
            "views": [(False, "form")],
        }

    def action_open_audit_return(self) -> dict:
        rec = self.ensure_one() or self
        rec.refresh_checks()
        act = (
            self.env["ir.actions.actions"]
            .with_context(active_id=rec.id, active_model="account.return")
            ._for_xml_id("account_reports.action_view_account_audit_checks")
        )
        act["domain"] = [("return_id", "=", rec.id)]
        act["context"] = {
            "default_return_id": rec.id,
            "active_audit_id": rec.id,
            "active_id": rec.id,
            "active_model": "account.return",
            "search_default_group_cycle": 1,
        }
        return act

    def action_open_audit_balances(self) -> dict:
        rec_id = (
            self.id
            if len(self) == 1 and self.id
            else (self.env.context.get("active_audit_id") or self.env.context.get("active_id"))
        )
        act = self.env["ir.actions.actions"]._for_xml_id(
            "account_reports.action_view_account_balances"
        )
        act["context"] = {
            "active_audit_id": rec_id,
            "active_id": rec_id,
            "active_model": "account.return",
            "search_default_account_with_entries": 1,
        }
        return act

    @api.model
    def action_open_tax_return_view(self) -> dict:
        self._generate_or_refresh_for_companies(self.env.companies)
        return self.env["ir.actions.actions"]._for_xml_id(
            "account_reports.action_view_account_return"
        )

    def action_refresh_return(self) -> dict:
        recs = self.exists()
        if recs:
            recs.sudo().refresh_checks()
        return {"type": "ir.actions.client", "tag": "reload"}

    @api.model
    def _generate_or_refresh_for_companies(self, companies) -> None:
        today = fields.Date.context_today(self)
        rtype_env = self.env["account.return.type"]
        all_types = rtype_env.search([("category", "=", "account_return")])
        rtypes = all_types.filtered(lambda rt: rt.auto_generate and rt.active)
        inactive_ids = all_types.filtered(lambda rt: not rt.active).ids
        if inactive_ids:
            self.sudo().search([("type_id", "in", inactive_ids)]).unlink()
        for comp in companies:
            for rtype in rtypes:
                if rtype.country_id and comp.country_id != rtype.country_id:
                    continue
                periodicity = (
                    comp.account_return_periodicity
                    if rtype.is_tax_return_type
                    else rtype.default_deadline_periodicity
                ) or "monthly"
                d_from, d_to = compute_return_period(today, periodicity, comp)
                existing = self.sudo().search(
                    [
                        ("company_id", "=", comp.id),
                        ("type_id", "=", rtype.id),
                        ("date_from", "=", d_from),
                        ("date_to", "=", d_to),
                    ],
                    limit=1,
                )
                if not existing:
                    delay = (
                        comp.account_return_reminder_day
                        if rtype.is_tax_return_type
                        else rtype.default_deadline_days_delay
                    )
                    label = d_to.strftime("%B %Y") if periodicity == "monthly" else str(d_to.year)
                    created = self.sudo().create(
                        {
                            "name": f"{rtype.name} {label}",
                            "type_id": rtype.id,
                            "company_id": comp.id,
                            "date_from": d_from,
                            "date_to": d_to,
                            "date_deadline": d_to + timedelta(days=delay or 7),
                        }
                    )
                    created.refresh_checks()
            comp.sudo().account_last_return_cron_refresh = fields.Datetime.now()

    @api.model
    def _cron_generate_or_refresh_returns(self) -> None:
        self._generate_or_refresh_for_companies(self.env["res.company"].sudo().search([]))

    @api.model
    def action_refresh_all_returns(self, return_ids=None) -> bool:
        if not (self.env.su or self.env.user.has_group("account.group_account_user")):
            raise AccessError(
                self.env._("You need Accountant rights to refresh tax returns.")
            )
        ids = return_ids or []
        recs = self.browse([int(i) for i in ids]).exists() if ids else self.browse()
        if recs:
            recs.refresh_checks()
        return True

    @api.model
    def _get_return_notification_users(self, company=None):
        company = company or self.env.company
        journal = company.account_tax_return_journal_id
        if not journal:
            journal = self.env["account.journal"].search(
                [("company_id", "=", company.id), ("is_tax_return_journal", "=", True)], limit=1
            )
        if not journal:
            journal = self.env["account.journal"].search(
                [("company_id", "=", company.id), ("type", "=", "general")], limit=1
            )
        has_email = bool(journal and journal.incoming_einvoice_notification_email)
        allowed_xmlids = (
            ("account.group_account_user", "account.group_account_readonly")
            if has_email
            else ("account.group_account_manager",)
        )
        users = self.env["res.users"].search(
            [("active", "=", True), ("company_ids", "in", [company.id])]
        )
        return users.filtered(
            lambda u: any(u.has_group(x) for x in allowed_xmlids)
            and not (
                u.has_group("account.group_account_basic")
                and not any(
                    u.has_group(x)
                    for x in (
                        "account.group_account_user",
                        "account.group_account_readonly",
                        "account.group_account_manager",
                    )
                )
            )
        )

    def _notify_return_recipients(self, subject, body):
        recs = self.exists()
        if not recs:
            return self.env["mail.mail"]
        company = recs[0].company_id
        users = self._get_return_notification_users(company)
        emails = [u.email for u in users if u.email]
        if not emails:
            return self.env["mail.mail"]
        return self.env["mail.mail"].sudo().create(
            [
                {
                    "subject": subject,
                    "body_html": body,
                    "email_to": ", ".join(emails),
                    "model": "account.return",
                    "res_id": rec.id,
                }
                for rec in recs
            ]
        )


class AccountingReturnCheck(models.Model):
    _name = "account.return.check"
    _description = "Accounting Return Automated Check"
    _order = "cycle_id asc, id asc"

    code = fields.Char("Code", index=True)
    type = fields.Selection(
        [("check", "Check"), ("file", "File")], "Type", default="check", required=True
    )
    template_id = fields.Many2one("account.return.check.template", "Template", ondelete="set null")
    name = fields.Char("Title", required=True)
    message = fields.Html("Description")
    notes = fields.Char("Notes")
    state = fields.Selection(string="State", related="result", store=True)
    result = fields.Selection(AUDIT_STATE_CHOICES, "Result", default="todo", required=True)
    records_count = fields.Integer("Record Count")
    records_name = fields.Char("Records Label", default="Records")
    records_model = fields.Char("Records Model")
    action = fields.Json("Drill-Down Action")
    attachment_ids = fields.Many2many("ir.attachment", string="Attachments")
    return_id = fields.Many2one(
        "account.return", "Return", required=True, ondelete="cascade", index=True
    )
    cycle_id = fields.Many2one("account.return.audit.cycle", "Cycle", index=True)
    approver_supervisor_ids = fields.Many2many("res.users", string="Reviewers / Supervisors")

    def write(self, vals):
        if vals.get("result") == "supervised" and not self.env.user.has_group(
            "account.group_account_manager"
        ):
            raise AccessError(
                self.env._("Only an Accounting Manager can mark a check as Supervised.")
            )
        if vals.get("result") in ("reviewed", "supervised"):
            vals = dict(vals, approver_supervisor_ids=[Command.link(self.env.user.id)])
        return super().write(vals)

    def action_set_reviewed(self) -> bool:
        return self.write({"result": "reviewed"})

    def action_set_supervised(self) -> bool:
        return self.write({"result": "supervised"})

    def action_set_anomaly(self) -> bool:
        return self.write({"result": "anomaly"})

    def action_set_todo(self) -> bool:
        return self.write({"result": "todo"})

    def action_open_check_records(self) -> dict:
        chk = self.ensure_one() or self
        if isinstance(chk.action, dict) and chk.action:
            return chk.action
        return {"type": "ir.actions.act_window_close"}


class AuditAccountStatus(models.Model):
    _name = "account.audit.account.status"
    _description = "Audit Working File Account Review Status"
    _order = "id asc"

    _uniq_pair = models.Constraint(
        "UNIQUE(audit_id, account_id)", "Each account has one status per working file."
    )

    audit_id = fields.Many2one(
        "account.return", "Working File", required=True, ondelete="cascade", index=True
    )
    account_id = fields.Many2one(
        "account.account", "Account", required=True, ondelete="cascade", index=True
    )
    status = fields.Selection(AUDIT_STATE_CHOICES, "Status", default="todo", required=True)

    @api.model_create_multi
    def create(self, vals_list):
        if any(v.get("status") == "supervised" for v in vals_list) and not self.env.user.has_group(
            "account.group_account_manager"
        ):
            raise AccessError(
                self.env._("Only an Accounting Manager can assign Supervised status.")
            )
        return super().create(vals_list)

    def write(self, vals):
        if vals.get("status") == "supervised" and not self.env.user.has_group(
            "account.group_account_manager"
        ):
            raise AccessError(
                self.env._("Only an Accounting Manager can assign Supervised status.")
            )
        return super().write(vals)
