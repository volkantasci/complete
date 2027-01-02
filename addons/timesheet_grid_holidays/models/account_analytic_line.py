# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from odoo import api, fields, models

APPROVED_STATES = ('validate', 'validate1')
PENDING_STATES = ('confirm',)


class AccountAnalyticLine(models.Model):
    _inherit = 'account.analytic.line'

    @api.model
    def grid_time_offs(self, start_date, end_date, employee_ids=()):
        """Time off and public holidays per employee over the grid period.

        Returns ``{str(employee_id): {date_iso: {'state', 'name', 'type'}}}`` with
        ``state`` in ``approved`` (validated time off), ``requested`` (pending
        request) or ``holiday`` (company public holiday). The timesheet grid
        uses it to mark the days its employees are away so a planner does not
        read zero hours as missing timesheets.
        """
        start_d = fields.Date.to_date(start_date)
        end_d = fields.Date.to_date(end_date)
        if not start_d or not end_d or end_d < start_d:
            return {}
        me_only = not employee_ids and bool(self.env.context.get('get_current_user_time_off'))
        if me_only:
            employees = self.env.user.employee_id.sudo()
        else:
            employees = self.env['hr.employee'].sudo().browse(
                [int(emp_id) for emp_id in employee_ids if emp_id]
            ).exists()
        if not employees:
            return {}

        def result_key(emp):
            return 'me' if me_only else str(emp.id)
        tz = ZoneInfo(self.env.user.tz or 'UTC')
        day_from = datetime.combine(start_d, time.min).replace(tzinfo=tz)
        day_to = datetime.combine(end_d, time.max).replace(tzinfo=tz)
        start_utc = day_from.astimezone(ZoneInfo('UTC')).replace(tzinfo=None)
        end_utc = day_to.astimezone(ZoneInfo('UTC')).replace(tzinfo=None)
        leaves = self.env['hr.leave'].sudo().search([
            ('employee_id', 'in', employees.ids),
            ('state', 'in', APPROVED_STATES + PENDING_STATES),
            ('date_from', '<=', end_utc),
            ('date_to', '>=', start_utc),
        ])
        holidays = self.env['resource.calendar.leaves'].sudo().search([
            ('resource_id', '=', False),
            ('holiday_id', '=', False),
            ('date_from', '<=', end_utc),
            ('date_to', '>=', start_utc),
        ])
        result = {result_key(emp): {} for emp in employees}
        day = start_d
        while day <= end_d:
            day_start = datetime.combine(day, time.min).replace(tzinfo=tz)
            day_end = datetime.combine(day, time.max).replace(tzinfo=tz)
            day_start_utc = day_start.astimezone(ZoneInfo('UTC')).replace(tzinfo=None)
            day_end_utc = day_end.astimezone(ZoneInfo('UTC')).replace(tzinfo=None)
            for emp in employees:
                for leave in leaves:
                    if leave.employee_id != emp:
                        continue
                    if leave.date_from <= day_end_utc and leave.date_to >= day_start_utc:
                        result[result_key(emp)][day.isoformat()] = {
                            'state': 'approved' if leave.state in APPROVED_STATES else 'requested',
                            'name': leave.display_name or '',
                            'type': leave.work_entry_type_id.name or self.env._('Time Off'),
                        }
                        break
                for holiday in holidays:
                    if holiday.calendar_id and holiday.calendar_id != emp.resource_calendar_id:
                        continue
                    if holiday.date_from <= day_end_utc and holiday.date_to >= day_start_utc:
                        result[result_key(emp)].setdefault(day.isoformat(), {
                            'state': 'holiday',
                            'name': holiday.name or '',
                            'type': self.env._('Public holiday'),
                        })
                        break
            day += timedelta(days=1)
        return result
