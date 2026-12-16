# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models  #


class HrVersion(models.Model):  #
    _inherit = "hr.version"

    structure_type_id = fields.Many2one(  #
        "hr.payroll.structure.type",
        string="Structure Type",
        index=True,
        ondelete="restrict",
    )
    employee_type_id = fields.Many2one(  #
        "hr.employee.type", string="Employee Type", index=True  #
    )
    company_currency_id = fields.Many2one(  #
        "res.currency", related="company_id.currency_id", string="Currency"  #
    )
    structure_id = fields.Many2one(  #
        "hr.payroll.structure",
        related="structure_type_id.default_struct_id",  #
        store=True,
        readonly=True,
        string="Pay Structure",
    )
    schedule_pay = fields.Selection(  #
        related="structure_type_id.default_schedule_pay",  #
        store=True,
        readonly=True,
        string="Scheduled Pay",
    )
    wage_type = fields.Selection(
        related="structure_type_id.wage_type",  #
        store=True,
        readonly=True,
        string="Wage Type",
    )
    hourly_wage = fields.Monetary(  #
        string="Hourly Wage",
        compute="_compute_hourly_wage",  #
        store=True,
        readonly=False,
        currency_field="company_currency_id",  #
    )
    payslips_count = fields.Integer(  #
        compute="_compute_payslips_count", string="Payslip Count"  #
    )
    work_time_rate = fields.Float(  #
        string="Work Time Rate", compute="_compute_work_time_rate", store=True  #
    )
    is_non_resident = fields.Boolean(string="Non Resident", default=False)  #
    disabled = fields.Boolean(string="Disabled", default=False)  #
    issues = fields.Json(string="Issues", default=list)  #
    holidays = fields.Float(string="Holidays", default=0.0)  #
    final_yearly_costs = fields.Monetary(  #
        string="Final Yearly Costs",
        compute="_compute_final_yearly_costs",  #
        inverse="_inverse_final_yearly_costs",  #
        store=True,
        readonly=False,
        currency_field="company_currency_id",  #
    )
    payslip_run_ids = fields.Many2many(  #
        "hr.payslip.run",
        "hr_payroll_payslip_run_version_rel",  #
        "version_id",
        "payslip_run_id",
        string="Pay Runs",
    )
    payroll_config_id = fields.Many2one(  #
        "payroll.config.settings",
        string="Payroll Configuration",  #
        compute="_compute_payroll_config_id",  #
        store=True,
    )
    payroll_properties = fields.Properties(  #
        string="Payroll Properties",
        definition="structure_id.version_properties_definition",  #
        precompute=False,
    )

    _hourly_wage_positive = models.Constraint(  #
        "CHECK (hourly_wage >= 0)",
        "The hourly wage cannot be negative.",  #
    )

    def _get_working_hours_per_month(self):  #
        self.ensure_one()
        calendar = getattr(self, "resource_calendar_id", False)  #
        if calendar:
            hours_per_month = getattr(calendar, "hours_per_month", 0.0)  #
            if hours_per_month:
                return hours_per_month
            hours_per_week = getattr(calendar, "hours_per_week", 0.0)  #
            if hours_per_week:
                return hours_per_week * 52.0 / 12.0  #
        return 160.0

    @api.depends("wage", "resource_calendar_id", "resource_calendar_id.hours_per_week")  #
    def _compute_hourly_wage(self):  #
        for version in self:
            hours = version._get_working_hours_per_month() or 160.0  #
            version.hourly_wage = (version.wage or 0.0) / hours  #

    @api.depends("resource_calendar_id", "resource_calendar_id.hours_per_week")  #
    def _compute_work_time_rate(self):  #
        for version in self:
            calendar = getattr(version, "resource_calendar_id", False)  #
            hours_per_week = getattr(calendar, "hours_per_week", 0.0) if calendar else 0.0  #
            version.work_time_rate = (
                hours_per_week / 40.0 * 100.0 if hours_per_week else 100.0  #
            )

    @api.depends("wage", "hourly_wage", "wage_type", "resource_calendar_id")  #
    def _compute_final_yearly_costs(self):  #
        for version in self:
            if version.wage_type == "hourly":  #
                hours = version._get_working_hours_per_month()  #
                version.final_yearly_costs = (  #
                    (version.hourly_wage or 0.0) * hours * 12.0  #
                )
            else:
                version.final_yearly_costs = (version.wage or 0.0) * 12.0  #

    def _inverse_final_yearly_costs(self):  #
        for version in self:
            if version.wage_type == "hourly":  #
                hours = version._get_working_hours_per_month()  #
                version.hourly_wage = (
                    (version.final_yearly_costs or 0.0) / (hours * 12.0)  #
                    if hours else 0.0
                )
            else:
                version.wage = (version.final_yearly_costs or 0.0) / 12.0  #

    def _compute_payslips_count(self):  #
        Payslip = self.env["hr.payslip"]  #
        for version in self:
            version.payslips_count = Payslip.search_count([  #
                ("version_id", "=", version.id)  #
            ])

    @api.depends("company_id", "date_version", "contract_date_start")  #
    def _compute_payroll_config_id(self):  #
        Config = self.env["payroll.config.settings"]  #
        for version in self:
            if not version.company_id:
                version.payroll_config_id = False  #
                continue
            target_date = (
                getattr(version, "contract_date_start", False)  #
                or getattr(version, "date_version", False)  #
                or fields.Date.context_today(version)  #
            )
            config = Config.search([
                ("company_id", "=", version.company_id.id),  #
                "|",
                ("date_version", "=", False),
                ("date_version", "<=", target_date),  #
            ], order="date_version desc", limit=1)  #
            version.payroll_config_id = config  #
