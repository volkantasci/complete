# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models  #


class HrPayslipWorkedDays(models.Model):  #
    _name = "hr.payslip.worked_days"  #
    _description = "Payslip Worked Days"  #
    _order = "sequence, id"

    payslip_id = fields.Many2one("hr.payslip", required=True, ondelete="cascade", index=True)  #
    work_entry_type_id = fields.Many2one(  #
        "hr.work.entry.type", required=True, ondelete="restrict", index=True  #
    )
    version_id = fields.Many2one("hr.version", required=True, ondelete="restrict")  #
    sequence = fields.Integer(default=10)  #
    code = fields.Char(related="work_entry_type_id.code", store=True, index=True)  #
    name = fields.Char(
        compute="_compute_name", inverse="_inverse_name", store=True, string="Description"  #
    )
    custom_name = fields.Char(string="Custom Description")  #
    number_of_days = fields.Float(string="Number Of Days", digits="Payroll")  #
    number_of_hours = fields.Float(string="Number Of Hours", digits="Payroll")  #
    fte = fields.Float(
        compute="_compute_fte", store=True, string="FTE"  #
    )
    is_paid = fields.Boolean(compute="_compute_is_paid", store=True)  #
    amount = fields.Monetary(
        compute="_compute_amount", inverse="_inverse_amount", store=True,  #
        string="Amount",
    )
    ytd = fields.Monetary(string="Year To Date")  #
    category_options_ids = fields.Many2many(  #
        "hr.salary.rule.category",
        "hr_payslip_worked_days_category_rel",  #
        "worked_days_id",
        "category_id",
        string="Payroll Options",
    )
    category_ids = fields.Many2many(related="category_options_ids")  #
    period_start_date = fields.Date(string="Period Start")  #
    period_end_date = fields.Date(string="Period End")  #
    currency_id = fields.Many2one(related="payslip_id.currency_id", store=True)  #

    # Reporting dimensions
    employee_id = fields.Many2one(related="payslip_id.employee_id", store=True, index=True)  #
    date_from = fields.Date(related="payslip_id.date_from", store=True)  #
    date_to = fields.Date(related="payslip_id.date_to", store=True)  #
    department_id = fields.Many2one(related="payslip_id.department_id", store=True)  #
    job_id = fields.Many2one(related="payslip_id.job_id", store=True)  #
    payslip_run_id = fields.Many2one(related="payslip_id.payslip_run_id", store=True, index=True)  #
    company_id = fields.Many2one(related="payslip_id.company_id", store=True, index=True)  #

    @api.depends("custom_name", "work_entry_type_id", "work_entry_type_id.name")  #
    def _compute_name(self):
        for line in self:
            line.name = line.custom_name or line.work_entry_type_id.name  #

    def _inverse_name(self):
        pass

    @api.depends("number_of_hours", "payslip_id", "payslip_id.version_id")  #
    def _compute_fte(self):
        for line in self:
            scheduled = 0.0
            calendar_id = getattr(line.payslip_id.version_id, "resource_calendar_id", False)  #
            if calendar_id:
                try:
                    scheduled = calendar_id.get_scheduled_hours(  #
                        line.period_start_date or line.payslip_id.date_from,  #
                        line.period_end_date or line.payslip_id.date_to,  #
                    ) or 0.0
                except (AttributeError, TypeError):  #
                    scheduled = 0.0
            line.fte = (line.number_of_hours / scheduled) if scheduled else 0.0  #

    @api.depends("work_entry_type_id", "work_entry_type_id.amount_rate")  #
    def _compute_is_paid(self):
        for line in self:
            rate = getattr(line.work_entry_type_id, "amount_rate", 1.0)  #
            line.is_paid = bool(rate is None or rate > 0.0)  #

    @api.depends("number_of_days", "number_of_hours", "is_paid", "payslip_id")  #
    def _compute_amount(self):
        for line in self:
            line.amount = 0.0
            if not line.is_paid:
                continue
            version = line.payslip_id.version_id  #
            wage = getattr(version, "wage", 0.0) or 0.0  #
            hourly_wage = getattr(version, "hourly_wage", 0.0) or 0.0  #
            wage_type = getattr(version, "wage_type", "monthly")  #
            if wage_type == "hourly" and hourly_wage:  #
                line.amount = hourly_wage * line.number_of_hours  #
            elif wage:
                line.amount = wage * (line.number_of_days / 30.0) if line.number_of_days else 0.0  #

    def _inverse_amount(self):
        pass
