# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models  #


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
        required=True, index=True, tracking=True, string="Start Date"  #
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
        compute="_compute_wrong_data_flags", store=True  #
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
