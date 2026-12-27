# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models  #


class HrPayslip(models.Model):  #
    _name = "hr.payslip"
    _description = "Payslip"
    _inherit = ["mail.thread.main.attachment", "mail.activity.mixin"]  #
    _order = "date_from desc, id desc"  #

    name = fields.Char(compute="_compute_name", store=True, string="Reference")  #
    title = fields.Char(string="Title")  #
    period_label = fields.Char(
        compute="_compute_period_label", store=True, string="Period"  #
    )
    pdf_preview = fields.Boolean(
        compute="_compute_pdf_preview", string="Payslip Preview"  #
    )
    employee_id = fields.Many2one(  #
        "hr.employee", required=True, index=True, string="Employee"  #
    )
    version_id = fields.Many2one(
        "hr.version",
        string="Employee Version",
        compute="_compute_version_id",  #
        store=True,
        precompute=True,
        readonly=False,
        tracking=True,
        copy=False,
    )
    allowed_version_ids = fields.Many2many(  #
        "hr.version", compute="_compute_allowed_version_ids"  #
    )
    struct_id = fields.Many2one(
        "hr.payroll.structure",
        string="Pay Structure",
        compute="_compute_struct_id",
        store=True,
        readonly=False,
        index=True,
        tracking=True,
    )
    structure_code = fields.Char(related="struct_id.code", string="Structure Code")  #
    struct_type_id = fields.Many2one(  #
        related="struct_id.type_id", string="Structure Type", store=True  #
    )
    wage_type = fields.Selection(related="version_id.wage_type", store=True)  #
    wage = fields.Monetary(related="version_id.wage", string="Wage")  #
    hourly_wage = fields.Monetary(related="version_id.hourly_wage", string="Hourly Wage")  #
    schedule_pay = fields.Selection(  #
        related="version_id.schedule_pay", store=True, string="Scheduled Pay"  #
    )
    department_id = fields.Many2one(  #
        "hr.department", compute="_compute_org_dimensions", store=True, readonly=False  #
    )
    job_id = fields.Many2one(
        "hr.job", compute="_compute_org_dimensions", store=True, readonly=False  #
    )
    employee_type_id = fields.Many2one(  #
        "hr.employee.type",
        compute="_compute_org_dimensions",  #
        store=True,
        readonly=False,
    )
    is_company_executive = fields.Boolean(  #
        compute="_compute_is_company_executive",  #
        store=True,
        string="Business Leader",  #
    )
    company_id = fields.Many2one(
        "res.company",
        required=True,
        index=True,
        compute="_compute_company_id",  #
        store=True,
        precompute=True,
        default=lambda self: self.env.company,  #
        readonly=False,
    )
    country_id = fields.Many2one(
        related="company_id.country_id", store=True, string="Country"  #
    )
    country_code = fields.Char(related="country_id.code", string="Country Code")  #
    currency_id = fields.Many2one(  #
        "res.currency",
        required=True,
        compute="_compute_company_id",  #
        store=True,
        precompute=True,
        default=lambda self: self.env.company.currency_id,  #
        readonly=False,
    )
    payroll_config_id = fields.Many2one(  #
        "payroll.config.settings",
        compute="_compute_payroll_config_id",  #
        store=True,
        string="Payroll Configuration",  #
    )

    date_from = fields.Date(
        required=True,
        index=True,
        tracking=True,
        string="Start Date",  #
        default=lambda self: fields.Date.context_today(self).replace(day=1),  #
    )
    date_to = fields.Date(
        required=True,
        compute="_compute_date_to",
        store=True,
        tracking=True,
        string="End Date",
    )
    state = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("validated", "Validated"),
            ("paid", "Paid"),
            ("cancel", "Cancelled"),
        ],
        default="draft",
        index=True,
    )
    state_display = fields.Selection(  #
        selection=[
            ("01_error", "Error"),
            ("02_warning", "Warning"),
            ("03_draft", "Draft"),
            ("04_validated", "Validated"),  #
            ("05_paid", "Paid"),
            ("06_cancel", "Cancelled"),
        ],
        compute="_compute_state_display",  #
        string="Status",
    )
    paid = fields.Boolean(compute="_compute_paid", store=True)  #
    done_date = fields.Datetime(string="Validation Date", readonly=True, copy=False)  #
    paid_date = fields.Date(string="Payment Date", readonly=True, copy=False)  #
    compute_date = fields.Date(string="Computed On", readonly=True)  #
    credit_note = fields.Boolean(default=False)  #
    edited = fields.Boolean(default=False)  #
    queued_for_pdf = fields.Boolean(default=False, copy=False)  #

    worked_days_line_ids = fields.One2many(  #
        "hr.payslip.worked_days", "payslip_id", string="Worked Days"  #
    )
    input_line_ids = fields.One2many("hr.payslip.input", "payslip_id", string="Inputs")  #
    line_ids = fields.One2many("hr.payslip.line", "slip_id", string="Salary Rules")  #
    salary_attachment_ids = fields.Many2many(  #
        "hr.salary.attachment",
        "hr_payslip_hr_salary_attachment_rel",  #
        "payslip_id",
        "salary_attachment_id",
        string="Payslip Adjustments",
    )
    salary_attachment_count = fields.Integer(  #
        compute="_compute_salary_attachment_count", string="Adjustment Count"  #
    )
    payslip_run_id = fields.Many2one(  #
        "hr.payslip.run", string="Pay Run", index=True, ondelete="cascade"  #
    )
    sum_worked_days = fields.Float(  #
        compute="_compute_worked_totals", string="Worked Days Total"  #
    )
    sum_worked_hours = fields.Float(  #
        compute="_compute_worked_totals", string="Worked Hours Total"  #
    )
    sum_worked_paid_days = fields.Float(  #
        compute="_compute_worked_totals", string="Paid Days Total"  #
    )
    sum_worked_paid_hours = fields.Float(  #
        compute="_compute_worked_totals", string="Paid Hours Total"  #
    )
    basic_wage = fields.Monetary(
        compute="_compute_totals", store=True, string="Basic Wage"  #
    )
    gross_wage = fields.Monetary(
        compute="_compute_totals", store=True, string="Gross Wage"  #
    )
    net_wage = fields.Monetary(compute="_compute_totals", store=True, string="Net Wage")  #
    employer_cost = fields.Monetary(  #
        compute="_compute_totals", store=True, string="Employer Cost"  #
    )
    ignore_worked_day_lines = fields.Boolean(  #
        default=False, string="Ignore Worked Day Lines"  #
    )
    ytd_computation = fields.Boolean(  #
        related="struct_id.ytd_computation", string="YTD Computation"  #
    )
    has_negative_net_to_report = fields.Boolean(  #
        compute="_compute_negative_net", store=True  #
    )
    negative_net_to_report = fields.Boolean(  #
        compute="_compute_negative_net", store=True  #
    )

    # Validation, payment & correction fields  #
    issues = fields.Json(string="Issues", default=list, copy=False)  #
    warning_count = fields.Integer(compute="_compute_issue_counts", store=True)  #
    error_count = fields.Integer(compute="_compute_issue_counts", store=True)  #
    is_wrong_version = fields.Boolean(  #
        compute="_compute_is_wrong_version", store=True  #
    )
    has_wrong_data = fields.Boolean(compute="_compute_wrong_data_flags", store=True)  #
    has_wrong_leaves = fields.Boolean(  #
        compute="_compute_wrong_data_flags", store=True  #
    )
    keep_wrong_version = fields.Boolean(default=False)  #
    is_wrong_company_version = fields.Boolean(  #
        compute="_compute_wrong_data_flags", store=True  #
    )
    is_wrong_duration = fields.Boolean(  #
        compute="_compute_wrong_data_flags", store=True  #
    )
    payment_report = fields.Binary(  #
        string="Payment Report", attachment=True, copy=False  #
    )
    payment_report_filename = fields.Char(copy=False)  #
    payment_report_date = fields.Datetime(copy=False)  #
    is_refund_payslip = fields.Boolean(default=False, readonly=True)  #
    is_refunded = fields.Boolean(default=False, readonly=True)  #
    is_corrected = fields.Boolean(default=False, readonly=True)  #
    is_correction_payslip = fields.Boolean(default=False, readonly=True)  #
    correction_net_delta = fields.Monetary(  #
        compute="_compute_correction_net_delta", store=True, string="Correction Net Delta"  #
    )
    origin_payslip_id = fields.Many2one(  #
        "hr.payslip",
        string="Origin Payslip",
        index=True,
        ondelete="set null",
        copy=False,
    )
    related_payslip_ids = fields.One2many(  #
        "hr.payslip", "origin_payslip_id", string="Related Payslips"  #
    )
    related_payslip_count = fields.Integer(  #
        compute="_compute_related_payslip_count", string="Related Count"  #
    )

    _issues_dependencies = [  #
        "salary_attachment_ids.state",  #
        "salary_attachment_ids.date_start",  #
        "salary_attachment_ids.date_estimated_end",  #
        "salary_attachment_ids.date_end",  #
        "salary_attachment_ids.salary_rule_id",  #
        "salary_attachment_ids.amount",  #
        "salary_attachment_ids.paid_amount",  #
    ]

    _AutoComputeFields = (  #
        "employee_id", "version_id", "struct_id", "date_from", "date_to",  #
        "input_line_ids", "worked_days_line_ids",  #
    )
    _AutoComputeKeyFields = (  #
        "employee_id", "version_id", "struct_id", "date_from", "date_to",  #
    )

    def _get_company_executive_type(self):  #
        return self.env.ref(
            "hr.contract_type_company_executive", raise_if_not_found=False  #
        )

    @api.depends("employee_type_id")  #
    def _compute_is_company_executive(self):  #
        executive_type = self._get_company_executive_type()  #
        for slip in self:  #
            slip.is_company_executive = bool(
                executive_type and slip.employee_type_id == executive_type  #
            )

    def _get_auto_compute_payload(self):  #
        """Return whether the form requested auto-compute and the touch fields."""
        self.ensure_one()
        return bool(self.env.context.get("payslip_form_auto_compute"))  #

    @api.model_create_multi
    def create(self, vals_list):  #
        """R20/W2/A15: default the period and auto-compute form-created payslips."""
        prepared = []  #
        for vals in vals_list:  #
            vals = dict(vals)  #
            if not vals.get("date_from"):  #
                vals["date_from"] = fields.Date.context_today(self).replace(day=1)  #
            else:  #
                # web_save sends dates as ISO strings; normalise before  #
                # computing the default period end (R20/W2).  #
                vals["date_from"] = fields.Date.to_date(vals["date_from"])  #
            if not vals.get("date_to"):  #
                version = self.env["hr.version"]  #
                if vals.get("version_id"):  #
                    version = self.env["hr.version"].browse(vals["version_id"])  #
                elif vals.get("employee_id"):  #
                    employee = self.env["hr.employee"].browse(vals["employee_id"])  #
                    version = employee.version_id  #
                schedule = version.schedule_pay if version else "monthly"  #
                vals["date_to"] = self._get_period_end_for(vals["date_from"], schedule)  #
            prepared.append(vals)  #
        slips = super().create(prepared)  #
        auto_compute = bool(self.env.context.get("payslip_form_auto_compute"))  #
        skip_compute = bool(self.env.context.get("payslip_skip_auto_compute"))  #
        if auto_compute and not skip_compute:  #
            to_compute = slips.filtered(lambda slip: slip.employee_id)  #
            if to_compute:  #
                to_compute.compute_sheet()  #
        return slips  #

    def write(self, vals):  #
        log_inputs = bool(self.env.context.get("payslip_log_input_changes"))  #
        auto_compute = bool(self.env.context.get("payslip_form_auto_compute"))  #
        skip_compute = bool(self.env.context.get("payslip_skip_auto_compute"))  #
        touch_fields = set(self._AutoComputeFields)  #
        key_fields = set(self._AutoComputeKeyFields)  #
        logs = []  #
        if log_inputs and not (key_fields & set(vals)):  #
            for slip in self:  #
                logs.append((slip, slip._get_input_changes_log(vals)))  #
        result = super().write(vals)  #
        for slip, changes in logs:  #
            if changes:  #
                slip.message_post(body=changes)  #
        if auto_compute and not skip_compute and (touch_fields & set(vals)):  #
            compute_ctx = {}  #
            if "worked_days_line_ids" in vals:  #
                compute_ctx["payslip_skip_worked_days_sync"] = True  #
            self.with_context(**compute_ctx).compute_sheet()  #
        return result

    def _format_input_change_amount(self, amount):  #
        """Format an input amount with the application payroll digits."""
        return f"{amount:.2f}"  #

    def _log_added_input(self, salary_rule, amount, custom_name=False):  #
        """Post the inputs-updated chatter entry for a programmatic addition."""
        self.ensure_one()
        rule_label = salary_rule.display_name if salary_rule else ""  #
        change = self.env._(
            "Added %(rule)s: %(amount)s (%(name)s)",  #
            rule=rule_label,  #
            amount=self._format_input_change_amount(amount or 0.0),  #
            name=custom_name or "",  #
        )
        self.message_post(body=self.env._(
            "Inputs updated:\n- %(lines)s", lines=change  #
        ))
        return True  #

    def _get_input_changes_log(self, vals):  #
        """Build the chatter body describing form input edits.

        Handles added (CREATE command 0 and LINK 4), changed (UPDATE 1) and
        removed (DELETE 2) inputs. Rows whose amount/description did not change
        are skipped so a pure form catch-all sync stays silent.
        """
        self.ensure_one()
        commands = vals.get("input_line_ids") or []  #
        if not commands:  #
            return False
        changes = []  #
        old_lines = {line.id: line for line in self.input_line_ids}  #
        for command in commands:  #
            if not isinstance(command, (list, tuple)) or len(command) < 3:  #
                continue
            code, line_id, values = command[0], command[1], command[2]  #
            if code == 1 and line_id in old_lines:  #
                old = old_lines[line_id]  #
                if "amount" in values and values.get("amount") != old.amount:  #
                    changes.append(self.env._(
                        "Changed %(rule)s (%(name)s) from %(old)s to %(new)s",  #
                        rule=old.salary_rule_id.display_name,  #
                        name=old.name or "",  #
                        old=self._format_input_change_amount(old.amount),
                        new=self._format_input_change_amount(values.get("amount") or 0.0),  #
                    ))
                if (  #
                    "custom_name" in values  #
                    and values.get("custom_name") != old.custom_name  #
                ):
                    changes.append(self.env._(
                        "Changed description for %(rule)s from %(old)s to %(new)s",  #
                        rule=old.salary_rule_id.display_name,  #
                        old=old.custom_name or "",  #
                        new=values.get("custom_name") or "",  #
                    ))
            elif code in (0, 4) and isinstance(values, dict):  #
                rule = self.env["hr.salary.rule"].browse(values.get("salary_rule_id"))  #
                changes.append(self.env._(
                    "Added %(rule)s: %(amount)s (%(name)s)",  #
                    rule=rule.display_name,  #
                    amount=self._format_input_change_amount(values.get("amount") or 0.0),  #
                    name=values.get("custom_name") or "",  #
                ))
            elif code == 2 and line_id in old_lines:  #
                old = old_lines[line_id]  #
                changes.append(self.env._(
                    "Removed %(rule)s (%(name)s)",  #
                    rule=old.salary_rule_id.display_name,  #
                    name=old.name or "",  #
                ))
        if not changes:  #
            return False
        return self.env._("Inputs updated:\n- %(lines)s", lines="\n- ".join(changes))  #

    def action_compute_payslip(self):  #
        """R20/W2/A18: recompute draft payslips (cog Compute / save-and-compute)."""
        self.ensure_one()
        if self.state != "draft" or self.credit_note:  #
            return True  #
        self.with_context(payslip_skip_auto_compute=True).compute_sheet()  #
        return True  #

    def action_adjust_payslip(self):  #
        """Open the correction wizard without the paid-payslip option."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",  #
            "name": self.env._("Adjust Payslip"),  #
            "res_model": "hr.payslip.correction.wizard",  #
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_payslip_ids": [(6, 0, self.ids)],  #
                "default_correct_paid_payslips": False,  #
            },
        }
