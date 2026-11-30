# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import calendar
from datetime import datetime, time, timedelta

from odoo import api, fields, models


def _compute_next_reminder_dt(interval, delay, reference_date=None):
    """Compute next reminder execution datetime (delay days after week/month end)."""
    ref = reference_date or fields.Date.today()
    delay_days = max(0, int(delay or 0))
    if interval == "months":
        _, last_day = calendar.monthrange(ref.year, ref.month)
        period_end = ref.replace(day=last_day)
        target = period_end + timedelta(days=delay_days)
        if target <= ref:
            next_month_start = period_end + timedelta(days=1)
            _, next_last = calendar.monthrange(next_month_start.year, next_month_start.month)
            target = next_month_start.replace(day=next_last) + timedelta(days=delay_days)
        return datetime.combine(target, time(8, 0))

    # Weekly: Sunday end of current week (weekday 6) + delay days
    days_to_sunday = 6 - ref.weekday()
    week_end = ref + timedelta(days=days_to_sunday)
    target = week_end + timedelta(days=delay_days)
    if target <= ref:
        target = week_end + timedelta(days=7 + delay_days)
    return datetime.combine(target, time(8, 0))


def _previous_period_bounds(interval, today):
    if interval == "months":
        first_this = today.replace(day=1)
        last_prev = first_this - timedelta(days=1)
        first_prev = last_prev.replace(day=1)
        return first_prev, last_prev
    # Previous ISO week (Monday..Sunday)
    this_mon = today - timedelta(days=today.weekday())
    prev_mon = this_mon - timedelta(days=7)
    prev_sun = this_mon - timedelta(days=1)
    return prev_mon, prev_sun


class ResCompany(models.Model):
    _inherit = "res.company"

    timesheet_mail_employee_allow = fields.Boolean(
        string="Employee Reminder",
        default=True,
    )
    timesheet_mail_employee_delay = fields.Integer(
        string="Employee Reminder Delay",
        default=1,
    )
    timesheet_mail_employee_interval = fields.Selection(
        selection=[
            ("weeks", "after the end of the week"),
            ("months", "after the end of the month"),
        ],
        string="Employee Reminder Frequency",
        default="weeks",
    )
    timesheet_mail_employee_nextdate = fields.Datetime(
        string="Next Employee Reminder Date",
        readonly=True,
    )
    timesheet_mail_allow = fields.Boolean(
        string="Approver Reminder",
        default=True,
    )
    timesheet_mail_delay = fields.Integer(
        string="Approver Reminder Delay",
        default=3,
    )
    timesheet_mail_interval = fields.Selection(
        selection=[
            ("weeks", "after the end of the week"),
            ("months", "after the end of the month"),
        ],
        string="Approver Reminder Frequency",
        default="weeks",
    )
    timesheet_mail_nextdate = fields.Datetime(
        string="Next Approver Reminder Date",
        readonly=True,
    )

    def _recompute_timesheet_reminder_dates(self):
        today = fields.Date.today()
        for comp in self:
            vals = {}
            vals["timesheet_mail_employee_nextdate"] = (
                _compute_next_reminder_dt(
                    comp.timesheet_mail_employee_interval,
                    comp.timesheet_mail_employee_delay,
                    today,
                )
                if comp.timesheet_mail_employee_allow
                else False
            )
            vals["timesheet_mail_nextdate"] = (
                _compute_next_reminder_dt(
                    comp.timesheet_mail_interval,
                    comp.timesheet_mail_delay,
                    today,
                )
                if comp.timesheet_mail_allow
                else False
            )
            super(ResCompany, comp).write(vals)

    @api.model_create_multi
    def create(self, vals_list):
        companies = super().create(vals_list)
        companies._recompute_timesheet_reminder_dates()
        return companies

    def write(self, vals):
        res = super().write(vals)
        emp_keys = {
            "timesheet_mail_employee_allow",
            "timesheet_mail_employee_delay",
            "timesheet_mail_employee_interval",
        }
        mgr_keys = {
            "timesheet_mail_allow",
            "timesheet_mail_delay",
            "timesheet_mail_interval",
        }
        today = fields.Date.today()
        if emp_keys.intersection(vals):
            for comp in self:
                next_dt = (
                    _compute_next_reminder_dt(
                        comp.timesheet_mail_employee_interval,
                        comp.timesheet_mail_employee_delay,
                        today,
                    )
                    if comp.timesheet_mail_employee_allow
                    else False
                )
                super(ResCompany, comp).write({"timesheet_mail_employee_nextdate": next_dt})
        if mgr_keys.intersection(vals):
            for comp in self:
                next_dt = (
                    _compute_next_reminder_dt(
                        comp.timesheet_mail_interval,
                        comp.timesheet_mail_delay,
                        today,
                    )
                    if comp.timesheet_mail_allow
                    else False
                )
                super(ResCompany, comp).write({"timesheet_mail_nextdate": next_dt})
        return res

    @api.model
    def _cron_timesheet_reminder_employee(self):
        """Send reminder emails to active employees behind schedule for the completed period."""
        today = fields.Date.today()
        end_of_day = datetime.combine(today, time(23, 59, 59))
        template = self.env.ref(
            "timesheet_grid.mail_template_timesheet_reminder_user", raise_if_not_found=False
        )
        companies = self.search(
            [
                ("timesheet_mail_employee_allow", "=", True),
                ("timesheet_mail_employee_nextdate", "!=", False),
                ("timesheet_mail_employee_nextdate", "<=", end_of_day),
            ]
        )
        three_months_ago = today - timedelta(days=90)
        Line = self.env["account.analytic.line"].sudo()
        for comp in companies:
            period_start, period_end = _previous_period_bounds(
                comp.timesheet_mail_employee_interval, today
            )
            recent_groups = Line._read_group(
                [
                    ("company_id", "=", comp.id),
                    ("project_id", "!=", False),
                    ("employee_id", "!=", False),
                    ("date", ">=", three_months_ago),
                ],
                groupby=["employee_id"],
                aggregates=["__count"],
            )
            active_emps = (
                self.env["hr.employee"]
                .sudo()
                .browse([emp.id for emp, _cnt in recent_groups if emp and emp.active])
            )
            if active_emps and template:
                stats = active_emps.get_timesheet_and_working_hours(period_start, period_end)
                for emp in active_emps:
                    info = stats.get(emp.id) or {}
                    expected = float(info.get("units_to_work") or 0.0)
                    worked = float(info.get("worked_hours") or 0.0)
                    if expected > 0 and worked < expected and (emp.work_email or emp.user_id.email):
                        template.send_mail(emp.id, force_send=False)
            next_dt = _compute_next_reminder_dt(
                comp.timesheet_mail_employee_interval,
                comp.timesheet_mail_employee_delay,
                today,
            )
            super(ResCompany, comp).write({"timesheet_mail_employee_nextdate": next_dt})

    @api.model
    def _cron_timesheet_reminder(self):
        """Send reminder emails to approvers with pending team timesheets in completed period."""
        today = fields.Date.today()
        end_of_day = datetime.combine(today, time(23, 59, 59))
        template = self.env.ref(
            "timesheet_grid.mail_template_timesheet_reminder", raise_if_not_found=False
        )
        companies = self.search(
            [
                ("timesheet_mail_allow", "=", True),
                ("timesheet_mail_nextdate", "!=", False),
                ("timesheet_mail_nextdate", "<=", end_of_day),
            ]
        )
        Line = self.env["account.analytic.line"].sudo()
        for comp in companies:
            period_start, period_end = _previous_period_bounds(comp.timesheet_mail_interval, today)
            pending_groups = Line._read_group(
                [
                    ("company_id", "=", comp.id),
                    ("project_id", "!=", False),
                    ("validated", "=", False),
                    ("date", ">=", period_start),
                    ("date", "<=", period_end),
                    ("employee_id", "!=", False),
                ],
                groupby=["employee_id"],
                aggregates=["__count"],
            )
            approvers = self.env["res.users"].sudo()
            for emp, _cnt in pending_groups:
                if not emp:
                    continue
                approver = emp.timesheet_manager_id or (emp.parent_id and emp.parent_id.user_id)
                if approver and approver.active and approver.email:
                    approvers |= approver
            if approvers and template:
                for usr in approvers:
                    template.send_mail(usr.id, force_send=False)
            next_dt = _compute_next_reminder_dt(
                comp.timesheet_mail_interval,
                comp.timesheet_mail_delay,
                today,
            )
            super(ResCompany, comp).write({"timesheet_mail_nextdate": next_dt})
