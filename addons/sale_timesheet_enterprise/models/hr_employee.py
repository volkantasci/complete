# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import api, fields, models


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    billable_time_target = fields.Float(
        string="Monthly Billable Target",
        groups="hr_timesheet.group_hr_timesheet_user",
        help="Monthly target of billable hours for this employee.",
    )
    show_billable_time_target = fields.Boolean(
        string="Show Billable Time Target",
        related="company_id.timesheet_show_rates",  # company toggle
        readonly=True,
    )

    @api.model
    def get_all_billable_time_targets(self):  # all targets
        employees = self.sudo().search([("billable_time_target", ">", 0.0)])
        return {
            "targets": {emp.id: emp.billable_time_target for emp in employees},
            "show_rates": bool(self.env.company.timesheet_show_rates),
        }

    def _get_working_hours_for_range(self, date_from, date_to):
        self.ensure_one()
        start_d = fields.Date.to_date(date_from)
        stop_d = fields.Date.to_date(date_to)
        calendar = self.resource_calendar_id or self.company_id.resource_calendar_id
        if not calendar:
            return 0.0
        hours_per_day = float(calendar.hours_per_day or 8.0)
        days = 0
        while start_d <= stop_d:
            if start_d.weekday() < 5:
                days += 1
            start_d += timedelta(days=1)
        return round(days * hours_per_day, 2)

    @api.model
    def _get_timesheets_and_billable_working_hours_query(
        self, employee_ids, from_date, to_date
    ):  # query helper
        employees = self.sudo().browse(employee_ids)
        timesheets = (
            self.env["account.analytic.line"]
            .sudo()
            ._read_group(
                [
                    ("employee_id", "in", employee_ids),  # target employees
                    ("project_id", "!=", False),
                    ("date", ">=", fields.Date.to_date(from_date)),
                    ("date", "<=", fields.Date.to_date(to_date)),
                ],
                ["employee_id"],
                ["unit_amount:sum"],
            )
        )
        worked = {emp.id: float(amount or 0.0) for emp, amount in timesheets if emp}
        result = {}
        for emp in employees:
            result[emp.id] = {
                "worked_hours": round(worked.get(emp.id, 0.0), 2),
                "working_hours": emp._get_working_hours_for_range(from_date, to_date),
                "target": emp.billable_time_target,
            }
        return result

    @api.model
    def get_timesheet_target_show_rates_value(self):  # company setting
        return bool(self.env.company.timesheet_show_rates)

    @api.model
    def get_timesheet_and_target_hours_for_employees(self, date_start, date_stop):  # wire payload
        employees = self.sudo().search([("company_id", "in", self.env.companies.ids)])
        return self._get_timesheets_and_billable_working_hours_query(
            employees.ids, date_start, date_stop
        )


class HrEmployeePublic(models.Model):
    _inherit = "hr.employee.public"

    billable_time_target = fields.Float(
        string="Monthly Billable Target",
        groups="hr_timesheet.group_hr_timesheet_user",
        readonly=True,
    )
    show_billable_time_target = fields.Boolean(
        string="Show Billable Time Target",
        related="company_id.timesheet_show_rates",  # company toggle
        readonly=True,
    )
