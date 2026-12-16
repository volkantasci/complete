# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models  #


class HrPayrollHeadcount(models.Model):  #
    _name = "hr.payroll.headcount"  #
    _description = "Payroll Headcount"  #
    _order = "date_from desc, id desc"  #

    name = fields.Char(compute="_compute_name", store=True, string="Reference")  #
    company_id = fields.Many2one(
        "res.company",
        required=True,
        index=True,
        default=lambda self: self.env.company,  #
    )
    date_from = fields.Date(
        required=True, default=lambda self: fields.Date.context_today(self)  #
    )
    date_to = fields.Date(
        required=True, default=lambda self: fields.Date.context_today(self)  #
    )
    employee_count = fields.Integer(compute="_compute_employee_count", store=True)  #
    line_ids = fields.One2many(
        "hr.payroll.headcount.line", "headcount_id", string="Headcount Lines"  #
    )

    _dates_check = models.Constraint(  #
        "CHECK (date_from <= date_to)",  #
        "The headcount start date must be earlier than or equal to its end date.",  #
    )

    @api.depends("company_id", "date_from", "date_to")  #
    def _compute_name(self):
        for headcount in self:
            company = headcount.company_id.display_name if headcount.company_id else ""  #
            headcount.name = self.env._(
                "Headcount for %(company)s from %(date_from)s to %(date_to)s",  #
                company=company,
                date_from=headcount.date_from or "",  #
                date_to=headcount.date_to or "",  #
            )

    @api.depends("line_ids")
    def _compute_employee_count(self):  #
        for headcount in self:
            headcount.employee_count = len(headcount.line_ids)  #

    def _get_versions_in_range(self):  #
        self.ensure_one()
        Version = self.env["hr.version"].sudo()  #
        versions = Version.search([
            ("company_id", "=", self.company_id.id),  #
            ("employee_id.active", "=", True),  #
        ])
        result = Version.browse()
        for version in versions:
            date_start = (
                getattr(version, "contract_date_start", False)  #
                or getattr(version, "date_version", False)  #
            )
            date_end = getattr(version, "contract_date_end", False)  #
            if date_start and date_start > self.date_to:  #
                continue
            if date_end and date_end < self.date_from:  #
                continue
            result |= version
        return result

    def _get_or_create_working_rate(self, version):  #
        calendar = getattr(version, "resource_calendar_id", False)  #
        if not calendar:
            return self.env["hr.payroll.headcount.working.rate"]  #
        rate_model = self.env["hr.payroll.headcount.working.rate"]  #
        rate = rate_model.search([("calendar_id", "=", calendar.id)], limit=1)  #
        if not rate:
            rate = rate_model.create({
                "name": calendar.name,
                "calendar_id": calendar.id,
                "hours_per_week": calendar.hours_per_week,  #
                "work_time_rate": getattr(version, "work_time_rate", 100.0) or 100.0,  #
            })
        return rate

    def action_populate(self):
        for headcount in self:
            headcount.line_ids.unlink()
            values_to_create = []
            for version in headcount._get_versions_in_range():  #
                rate = headcount._get_or_create_working_rate(version)  #
                values = {
                    "headcount_id": headcount.id,
                    "version_id": version.id,
                    "employee_type": getattr(
                        getattr(version, "employee_type_id", False), "name", False  #
                    ),
                    "working_rate_ids": [(6, 0, rate.ids)],  #
                }
                values_to_create.append(values)  #
            if values_to_create:
                self.env["hr.payroll.headcount.line"].create(values_to_create)  #
        return True

    def action_open_lines(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",  #
            "name": self.env._("Headcount Lines"),  #
            "res_model": "hr.payroll.headcount.line",  #
            "view_mode": "list,form",
            "domain": [("headcount_id", "=", self.id)],  #
            "context": {"default_headcount_id": self.id},  #
        }


class HrPayrollHeadcountLine(models.Model):  #
    _name = "hr.payroll.headcount.line"  #
    _description = "Payroll Headcount Line"  #
    _order = "id"

    headcount_id = fields.Many2one(  #
        "hr.payroll.headcount", required=True, ondelete="cascade", index=True  #
    )
    version_id = fields.Many2one(
        "hr.version", required=True, ondelete="restrict", index=True  #
    )
    employee_id = fields.Many2one(  #
        "hr.employee", related="version_id.employee_id", store=True, index=True  #
    )
    department_id = fields.Many2one(  #
        "hr.department", related="version_id.department_id", store=True  #
    )
    job_id = fields.Many2one("hr.job", related="version_id.job_id", store=True)  #
    employee_type = fields.Char(string="Employee Type")  #
    currency_id = fields.Many2one(  #
        "res.currency", related="headcount_id.company_id.currency_id", store=True  #
    )
    wage_on_payroll = fields.Monetary(  #
        compute="_compute_wage_on_payroll", store=True, string="Wage On Payroll"  #
    )
    working_rate_ids = fields.Many2many(  #
        "hr.payroll.headcount.working.rate",  #
        "hr_payroll_headcount_line_working_rate_rel",  #
        "headcount_line_id",
        "working_rate_id",
        string="Working Rates",
    )

    @api.depends("version_id", "version_id.wage", "version_id.hourly_wage")  #
    def _compute_wage_on_payroll(self):  #
        for line in self:
            version = line.version_id
            wage = getattr(version, "wage", 0.0) or 0.0  #
            hourly_wage = getattr(version, "hourly_wage", 0.0) or 0.0  #
            wage_type = getattr(version, "wage_type", "monthly")  #
            if wage_type == "hourly" and hourly_wage:  #
                calendar = getattr(version, "resource_calendar_id", False)  #
                hours = getattr(calendar, "hours_per_month", 0.0) or 160.0  #
                line.wage_on_payroll = hourly_wage * hours  #
            else:
                line.wage_on_payroll = wage


class HrPayrollHeadcountWorkingRate(models.Model):  #
    _name = "hr.payroll.headcount.working.rate"  #
    _description = "Headcount Working Rate"  #
    _order = "sequence, id"

    name = fields.Char(required=True)  #
    sequence = fields.Integer(default=10)  #
    calendar_id = fields.Many2one("resource.calendar", string="Working Schedule")  #
    hours_per_week = fields.Float(string="Hours Per Week")  #
    work_time_rate = fields.Float(string="Work Time Rate")  #
