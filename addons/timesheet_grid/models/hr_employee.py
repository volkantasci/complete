# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, time
from zoneinfo import ZoneInfo

from odoo import api, fields, models
from odoo.exceptions import AccessError


def _employee_daily_hours_map(employee, start_d, end_d):
    """Compute scheduled daily working hours map {iso_date: hours} for an employee."""
    cal = employee.resource_calendar_id or employee.company_id.resource_calendar_id
    daily = {}
    if not cal or cal._is_fully_flexible():
        return daily

    tz_name = employee.tz or cal.tz or "UTC"
    tz = ZoneInfo(tz_name)
    start_dt = datetime.combine(start_d, time.min, tzinfo=tz)
    end_dt = datetime.combine(end_d, time.max, tzinfo=tz)

    if cal._is_flexible():
        # Flexible calendar with weekly/daily target: no fixed daily schedule, return target info
        return daily

    res = employee.resource_id
    res_per_tz = {tz: res} if res else None
    batch = cal._work_intervals_batch(start_dt, end_dt, resources_per_tz=res_per_tz)
    intervals = batch.get(res.id if res else False, [])
    for iv_start, iv_stop, _meta in intervals:
        local_day = iv_start.astimezone(tz).date().isoformat()
        hrs = max(0.0, (iv_stop - iv_start).total_seconds() / 3600.0)
        daily[local_day] = round(daily.get(local_day, 0.0) + hrs, 4)
    return daily


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    timesheet_manager_id = fields.Many2one(
        comodel_name="res.users",
        string="Timesheet Approver",
        compute="_compute_timesheet_manager",
        store=True,
        readonly=False,
        domain=lambda self: [
            (
                "all_group_ids",
                "in",
                self.env.ref("hr_timesheet.group_hr_timesheet_approver").id,
            )
        ],
        help="User responsible for reviewing and validating this employee's timesheets.",
    )
    last_validated_timesheet_date = fields.Date(
        string="Last Validated Timesheet Date",
        groups="hr_timesheet.group_timesheet_manager",
        help="Timesheets dated on or before this date are locked for non-managers.",
    )

    @api.depends("parent_id")
    def _compute_timesheet_manager(self):
        approver_group = self.env.ref(
            "hr_timesheet.group_hr_timesheet_approver", raise_if_not_found=False
        )
        for emp in self:
            prev_parent = emp._origin.parent_id if emp._origin else False
            was_synced = not emp.timesheet_manager_id or (
                prev_parent and emp.timesheet_manager_id == prev_parent.user_id
            )
            if was_synced and emp.parent_id and emp.parent_id.user_id:
                cand = emp.parent_id.user_id
                if not approver_group or approver_group in cand.all_group_ids:
                    emp.timesheet_manager_id = cand

    def write(self, vals):
        if vals.get("active") is False and "timesheet_manager_id" not in vals:
            vals = dict(vals, timesheet_manager_id=False)
        return super().write(vals)

    def get_daily_working_hours(self, start, stop):
        """Return {emp_id: {iso_date: hours, ...}} up to today + flexible prorated targets."""
        start_d = fields.Date.to_date(start)
        stop_d = fields.Date.to_date(stop)
        today = fields.Date.context_today(self)
        eff_stop = min(stop_d, today)
        result = {}
        for emp in self.sudo():
            cal = emp.resource_calendar_id or emp.company_id.resource_calendar_id
            if not cal or cal._is_fully_flexible():
                result[emp.id] = {"_flexible": True, "_fully_flexible": True, "_target": 0.0}
                continue
            if cal._is_flexible():
                if eff_stop >= start_d:
                    days_elapsed = (eff_stop - start_d).days + 1
                    prorated = round((float(cal.hours_per_week or 0.0) / 7.0) * days_elapsed, 4)
                else:
                    prorated = 0.0
                result[emp.id] = {
                    "_flexible": True,
                    "_fully_flexible": False,
                    "_target": prorated,
                }
                continue
            daily = _employee_daily_hours_map(emp, start_d, eff_stop) if eff_stop >= start_d else {}
            result[emp.id] = daily
        return result

    def get_timesheet_and_working_hours(self, start, stop):
        """Return {emp_id: {'units_to_work', 'worked_hours', 'date_start', 'date_stop'}}."""
        start_d = fields.Date.to_date(start)
        stop_d = fields.Date.to_date(stop)
        grouped = (
            self.env["account.analytic.line"]
            .sudo()
            ._read_group(
                [
                    ("project_id", "!=", False),
                    ("employee_id", "in", self.ids),
                    ("date", ">=", start_d),
                    ("date", "<=", stop_d),
                ],
                groupby=["employee_id"],
                aggregates=["unit_amount:sum"],
            )
        )
        worked_by_emp = {emp.id: float(tot or 0.0) for emp, tot in grouped if emp}
        result = {}
        for emp in self.sudo():
            cal = emp.resource_calendar_id or emp.company_id.resource_calendar_id
            if not cal or cal._is_fully_flexible():
                expected = 0.0
            elif cal._is_flexible():
                days = (stop_d - start_d).days + 1
                expected = round((float(cal.hours_per_week or 0.0) / 7.0) * days, 4)
            else:
                daily = _employee_daily_hours_map(emp, start_d, stop_d)
                expected = round(sum(daily.values()), 4)
            result[emp.id] = {
                "units_to_work": expected,
                "worked_hours": round(worked_by_emp.get(emp.id, 0.0), 4),
                "date_start": fields.Date.to_string(start_d),
                "date_stop": fields.Date.to_string(stop_d),
            }
        return result

    def get_timesheet_and_working_hours_for_employees(self, start, stop):
        """Return {emp_id: {'units_to_work', 'uom', 'worked_hours'}} for avatar variance badges."""
        base = self.get_timesheet_and_working_hours(start, stop)
        company = self.env.company
        uom_day = self.env.ref("uom.product_uom_day", raise_if_not_found=False)
        is_days = bool(uom_day and company.timesheet_encode_uom_id == uom_day)
        factor = (
            company.project_time_mode_id._compute_quantity(
                1.0, company.timesheet_encode_uom_id, round=False
            )
            if company.project_time_mode_id and company.timesheet_encode_uom_id
            else 1.0
        )
        result = {}
        for emp_id, info in base.items():
            result[emp_id] = {
                "units_to_work": round(info["units_to_work"] * factor, 4),
                "worked_hours": round(info["worked_hours"] * factor, 4),
                "uom": "days" if is_days else "hours",
            }
        return result

    def get_last_validated_timesheet_date(self):
        """Return {emp_id: iso_date_or_False}; empty dict for managers."""
        if not (self.env.su or self.env.user.has_group("hr_timesheet.group_hr_timesheet_user")):
            raise AccessError(self.env._("Timesheet access is required."))
        if self.env.su or self.env.user.has_group("hr_timesheet.group_timesheet_manager"):
            return {}
        return {
            emp.id: (
                fields.Date.to_string(emp.last_validated_timesheet_date)
                if emp.last_validated_timesheet_date
                else False
            )
            for emp in self.sudo()
        }


class HrEmployeePublic(models.Model):
    _inherit = "hr.employee.public"

    timesheet_manager_id = fields.Many2one(
        comodel_name="res.users",
        string="Timesheet Approver",
        readonly=True,
    )


class ResUsers(models.Model):
    _inherit = "res.users"

    @api.model
    def get_last_validated_timesheet_date(self):
        if not (self.env.su or self.env.user.has_group("hr_timesheet.group_hr_timesheet_user")):
            raise AccessError(self.env._("Timesheet access is required."))
        if self.env.su or self.env.user.has_group("hr_timesheet.group_timesheet_manager"):
            return False
        emp = self.env.user.employee_id.sudo()
        if not emp or not emp.last_validated_timesheet_date:
            return False
        return fields.Date.to_string(emp.last_validated_timesheet_date)

    @api.model
    def get_daily_working_hours(self, start, stop):
        emp = self.env.user.employee_id.sudo()
        if not emp:
            return {}
        return emp.get_daily_working_hours(start, stop).get(emp.id, {})
