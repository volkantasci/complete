# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models  #

_PAYROLL_GROUP = "hr_payroll.group_hr_payroll_user"  #


class HrEmployee(models.Model):  #
    _inherit = "hr.employee"

    slip_ids = fields.One2many(
        "hr.payslip", "employee_id", string="Payslips", groups=_PAYROLL_GROUP  #
    )
    payslip_count = fields.Integer(  #
        compute="_compute_payslip_count", string="Payslip Count", groups=_PAYROLL_GROUP  #
    )
    registration_number = fields.Char(  #
        string="Registration Number",
        copy=False,
        groups="hr.group_hr_user",
    )
    salary_attachment_ids = fields.One2many(  #
        "hr.salary.attachment",
        "employee_id",
        string="Payslip Adjustments",
        groups=_PAYROLL_GROUP,
    )
    salary_attachment_count = fields.Integer(  #
        compute="_compute_salary_attachment_count",  #
        string="Payslip Adjustment Count",  #
        groups=_PAYROLL_GROUP,
    )
    monthly_running_attachments = fields.Integer(  #
        compute="_compute_monthly_running_attachments",  #
        string="Running Monthly Adjustments",  #
        groups=_PAYROLL_GROUP,
    )
    review_state = fields.Selection(  #
        selection=[
            ("1_reviewed", "Reviewed"),
            ("2_to_review", "To Review"),
            ("3_anomaly", "Anomaly"),
        ],
        string="Review State",
        default="2_to_review",
        groups=_PAYROLL_GROUP,
    )
    date_to_review = fields.Date(string="Date To Review", groups=_PAYROLL_GROUP)  #
    external_code = fields.Char(string="External Code", groups=_PAYROLL_GROUP)  #
    off_cycle_invisible = fields.Boolean(  #
        string="Off-Cycle Invisible", default=False, groups=_PAYROLL_GROUP  #
    )
    payroll_currency_id = fields.Many2one(  #
        "res.currency",
        related="company_id.currency_id",  #
        string="Payroll Currency",
        groups=_PAYROLL_GROUP,
    )
    schedule_pay = fields.Selection(  #
        related="version_id.schedule_pay", string="Scheduled Pay", groups=_PAYROLL_GROUP  #
    )
    wage = fields.Monetary(
        related="version_id.wage",
        string="Wage",
        currency_field="payroll_currency_id",  #
        groups=_PAYROLL_GROUP,
    )
    wage_type = fields.Selection(
        related="version_id.wage_type", string="Wage Type", groups=_PAYROLL_GROUP  #
    )
    hourly_wage = fields.Monetary(  #
        related="version_id.hourly_wage",  #
        string="Hourly Wage",
        currency_field="payroll_currency_id",  #
        groups=_PAYROLL_GROUP,
    )
    work_time_rate = fields.Float(  #
        related="version_id.work_time_rate", string="Work Time Rate", groups=_PAYROLL_GROUP  #
    )
    disabled = fields.Boolean(
        related="version_id.disabled", string="Disabled", groups=_PAYROLL_GROUP  #
    )
    structure_type_id = fields.Many2one(  #
        related="version_id.structure_type_id",  #
        string="Structure Type",
        groups=_PAYROLL_GROUP,
    )
    structure_id = fields.Many2one(  #
        related="version_id.structure_id",  #
        string="Pay Structure",
        groups=_PAYROLL_GROUP,
    )
    payroll_properties = fields.Json(  #
        compute="_compute_payroll_properties",  #
        string="Payroll Properties",
        groups=_PAYROLL_GROUP,
    )
    final_yearly_costs = fields.Monetary(  #
        related="version_id.final_yearly_costs",  #
        string="Final Yearly Costs",
        currency_field="payroll_currency_id",  #
        groups=_PAYROLL_GROUP,
    )
    issues = fields.Json(
        related="version_id.issues", string="Payroll Issues", groups=_PAYROLL_GROUP  #
    )

    _registration_number_uniq = models.UniqueIndex(  #
        "(registration_number, company_id) WHERE (registration_number IS NOT NULL)",  #
        "An employee registration number must be unique per company.",  #
    )

    @api.depends("slip_ids")
    def _compute_payslip_count(self):  #
        for employee in self:
            employee.payslip_count = len(employee.slip_ids)  #

    @api.depends("salary_attachment_ids")  #
    def _compute_salary_attachment_count(self):  #
        for employee in self:
            employee.salary_attachment_count = len(employee.salary_attachment_ids)  #

    @api.depends("salary_attachment_ids.state", "salary_attachment_ids.is_recurring")  #
    def _compute_monthly_running_attachments(self):  #
        for employee in self:
            attachments = employee.salary_attachment_ids.filtered(  #
                lambda attachment: attachment.state == "1_open"  #
                and attachment.is_recurring
            )
            employee.monthly_running_attachments = len(attachments)  #

    @api.depends("version_id", "version_id.payroll_properties")  #
    def _compute_payroll_properties(self):  #
        for employee in self:
            version = employee.version_id
            employee.payroll_properties = version.payroll_properties if version else {}  #

    def action_open_payslips(self):  #
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",  #
            "name": self.env._("Payslips"),  #
            "res_model": "hr.payslip",
            "view_mode": "list,form",
            "domain": [("employee_id", "=", self.id)],  #
            "context": {"default_employee_id": self.id},  #
        }

    def action_open_salary_attachments(self):  #
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",  #
            "name": self.env._("Payslip Adjustments"),  #
            "res_model": "hr.salary.attachment",  #
            "view_mode": "list,form",
            "domain": [("employee_id", "=", self.id)],  #
            "context": {"default_employee_id": self.id},  #
        }
