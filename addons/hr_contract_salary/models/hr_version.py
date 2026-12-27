# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, time
from zoneinfo import ZoneInfo

from dateutil.relativedelta import relativedelta
from odoo import fields as odoo_fields
from odoo import models as odoo_models

_PAYROLL_GROUPS = "hr_payroll.group_hr_payroll_user"


class OfferContractVersion(odoo_models.Model):
    _inherit = "hr.version"

    origin_version_id = odoo_fields.Many2one(
        "hr.version",
        string='Origin Version',
        index=True,
        ondelete="set null",
    )
    hash_token = odoo_fields.Char(
        string='Hash Token', copy=False, index=True
    )
    applicant_id = odoo_fields.Many2one(
        "hr.applicant",
        string='Applicant',
        index=True,
        ondelete="set null",
        groups=_PAYROLL_GROUPS,
    )
    sign_template_id = odoo_fields.Many2one(
        "sign.template",
        string='Sign Template',
    )
    sign_template_signatories_ids = odoo_fields.One2many(
        "hr.contract.signatory",
        "contract_template_id",
        string='Signatories',
    )
    contract_update_template_id = odoo_fields.Many2one(
        "sign.template",
        string='Contract Update Sign Template',
    )
    contract_update_signatories_ids = odoo_fields.One2many(
        "hr.contract.signatory",
        "update_contract_template_id",
        string='Update Signatories',
    )
    salary_offer_ids = odoo_fields.One2many(
        "hr.contract.salary.offer",
        "employee_version_id",
        string='Salary Offers',
    )
    originated_offer_id = odoo_fields.Many2one(
        "hr.contract.salary.offer",
        string='Originated Salary Offer',
        index=True,
        ondelete="set null",
    )

    def _generate_salary_simulation_payslip(
        self, date_from=None, date_to=None
    ):
        self.ensure_one()
        employee = self.employee_id
        if not employee:
            return self.env["hr.payslip"]
        today = odoo_fields.Date.context_today(self)
        version_date = (
            odoo_fields.Date.to_date(self.date_version)
            or odoo_fields.Date.to_date(self.contract_date_start)
            or today
        )
        if date_from:
            date_from = odoo_fields.Date.to_date(date_from)
        else:
            start = max(today, version_date)
            date_from = start.replace(day=1)
        date_to = odoo_fields.Date.to_date(date_to) or (
            date_from + relativedelta(months=1, days=-1)
        )
        values = {
            "employee_id": employee.id,
            "date_from": date_from,
            "date_to": date_to,
            "version_id": self.id,
        }
        if self._fields.get("structure_id") and self.structure_id:
            values["struct_id"] = self.structure_id.id
        try:
            slip = self.env["hr.payslip"].new(values)
            self._apply_simulation_calendar(slip, date_from, date_to)
            slip.compute_sheet()
            return slip
        except Exception:
            return self.env["hr.payslip"]

    def _get_simulation_company_calendar(self):
        self.ensure_one()
        company = self.company_id or self.employee_id.company_id or self.env.company
        return company.resource_calendar_id

    def _apply_simulation_calendar(self, slip, date_from, date_to):
        """Simulate flexible employee calendars on the company calendar."""
        self.ensure_one()
        version_calendar = self.resource_calendar_id
        company_calendar = self._get_simulation_company_calendar()
        if (
            not version_calendar
            or not company_calendar
            or not version_calendar._is_flexible()
        ):
            return slip
        employee = self.employee_id
        tz_name = employee.tz or version_calendar.tz or self.env.company.tz
        try:
            from zoneinfo import ZoneInfo
        except ImportError:  # pragma: no cover
            ZoneInfo = None
        start = date_from
        end = date_to
        if ZoneInfo and tz_name:
            tz = ZoneInfo(tz_name)
            start_dt = datetime.combine(date_from, time.min, tzinfo=tz)
            end_dt = datetime.combine(date_to, time.max, tzinfo=tz)
            days_data = company_calendar._get_attendance_intervals_days_data(
                company_calendar._attendance_intervals_batch(
                    start_dt, end_dt
                )[False]
            )
        else:
            days_data = company_calendar.get_work_duration_data(
                start, end, compute_leaves=False
            )
        company_hours = company_calendar.hours_per_week or 0.0
        flexible_hours = version_calendar.hours_per_week or 0.0
        ratio = (
            flexible_hours / company_hours
            if company_hours
            else 1.0
        )
        days = days_data.get("days", 0.0) or 0.0
        hours = (days_data.get("hours", 0.0) or 0.0) * ratio
        work_type = slip._get_regular_work_entry_type()
        if not work_type:
            return slip
        lines = [
            {
                "work_entry_type_id": work_type.id,
                "number_of_days": days,
                "number_of_hours": hours,
                "version_id": self.id,
                "period_start_date": date_from,
                "period_end_date": date_to,
            }
        ]
        slip.worked_days_line_ids = [
            (0, 0, line_values) for line_values in lines
        ]
        return slip

    def _get_yearly_cost_sacrifice_ratio(self):
        self.ensure_one()
        holidays = self.holidays or 0.0
        if not holidays:
            return 1.0
        calendar = self.resource_calendar_id or self._get_simulation_company_calendar()
        if not calendar:
            return 1.0
        start = odoo_fields.Date.to_date(self.contract_date_start)
        end = odoo_fields.Date.to_date(self.contract_date_end)
        if not start:
            start = (
                odoo_fields.Date.to_date(self.date_version)
                or odoo_fields.Date.context_today(self)
            ).replace(month=1, day=1)
        if not end:
            end = start + relativedelta(years=1, days=-1)
        tz = ZoneInfo(self.env.company.tz or self.env.user.tz or "UTC")
        start_dt = datetime.combine(start, time.min, tzinfo=tz)
        end_dt = datetime.combine(end, time.max, tzinfo=tz)
        attendance_days = calendar._get_attendance_intervals_days_data(
            calendar._attendance_intervals_batch(start_dt, end_dt)[False]
        ).get("days", 0.0) or 0.0
        working_days = attendance_days
        if not working_days:
            return 1.0
        return 1.0 - (holidays / working_days)

    def _get_extra_time_off_yearly_cost(self, yearly_cost=None):
        """Yearly cost adjusted by the extra-time-off sacrifice ratio."""
        self.ensure_one()
        base = (
            self.final_yearly_costs
            if yearly_cost is None
            else yearly_cost
        ) or 0.0
        return base * self._get_yearly_cost_sacrifice_ratio()

