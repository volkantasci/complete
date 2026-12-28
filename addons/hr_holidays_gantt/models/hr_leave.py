# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from odoo import api, fields, models
from odoo.tools.date_utils import sum_intervals
from odoo.tools.intervals import Intervals


class HrLeave(models.Model):
    _name = 'hr.leave'
    _inherit = ['hr.leave', 'hhg.gantt.rows']

    @api.model_create_multi
    def create(self, vals_list):
        """R9: resolve hourly full/am/pm hours from the employee's schedule before creation.

        The Community create() does not run the request-duration onchange, so the hours of an
        hourly request created without explicit clock hours are resolved here.  The schedule
        lookup uses the elevated employee access inside ``_get_hour_from_to``; every other
        value and check stays under the creator's rights.
        """
        vals_list = [self._hhg_resolve_hourly_hours(vals) for vals in vals_list]
        return super().create(vals_list)

    @api.model
    def _hhg_resolve_hourly_hours(self, vals):
        """Fill ``request_hour_from/to`` of an hourly full/am/pm request (R9)."""
        if not vals or vals.get('request_hour_from') or vals.get('request_hour_to'):
            return vals
        duration = vals.get('request_duration') or 'full'
        if duration not in ('full', 'am', 'pm'):
            return vals
        type_id = (
            vals.get('work_entry_type_id')
            or self.env.context.get('default_work_entry_type_id')
        )
        if not type_id:
            return vals
        work_entry_type = self.env['hr.work.entry.type'].browse(type_id)
        if work_entry_type.request_unit != 'hour':
            return vals
        employee_id = vals.get('employee_id') or self.env.context.get('default_employee_id')
        date_from = (
            vals.get('request_date_from')
            or self.env.context.get('default_request_date_from')
        )
        date_to = vals.get('request_date_to') or date_from
        if not employee_id or not date_from or not date_to:
            return vals
        probe = self.new({
            **vals,
            'employee_id': employee_id,
            'request_date_from': date_from,
            'request_date_to': date_to,
            'request_duration': duration,
        })
        if duration == 'am':
            probe._set_request_hours(day_period='morning')
        elif duration == 'pm':
            probe._set_request_hours(day_period='afternoon')
        else:
            probe._set_request_hours()
        vals['request_hour_from'] = probe.request_hour_from
        vals['request_hour_to'] = probe.request_hour_to
        return vals

    @api.model
    @api.readonly
    def get_gantt_data(
        self,
        domain,
        groupby,
        read_specification,
        limit=None,
        offset=0,
        unavailability_fields=None,
        progress_bar_fields=None,
        start_date=None,
        stop_date=None,
        scale=None,
    ):
        """The Gantt data of the leave view: rows of R13, pill text of R10 (decision D1)."""
        scaled = self._hhg_scaled(start_date, stop_date, scale)
        if scaled._hhg_every_employee(groupby):
            domain = scaled._hhg_scoped_domain(domain)
        arguments = (
            domain, groupby, read_specification, limit, offset,
            unavailability_fields, progress_bar_fields, start_date, stop_date, scale)
        if scaled._hhg_every_employee(groupby):
            return scaled._get_gantt_data_with_empty(*arguments)
        return super(HrLeave, scaled).get_gantt_data(*arguments)

    @api.model
    def _gantt_progress_bar(self, group_field, record_ids, period_start, period_stop):
        """The hours label of the employee rows (R16, R5 of batch 047).

        Returns ``{employee id: {'value': hours}}``.

        Internal users only; another field than the employee gets the base answer. The window
        is the period's days read in the browser's zone (``tz`` of the context, else the
        user's), then the same wall-clock times in each employee's own zone. An employee whose
        schedule in effect today (``hhg_today`` of the context, the browser's day) is flexible
        gets the hours of the Approved requests that overlap the window; any other the working
        hours of the window less the leaves. The hours are computed with the user's own rights,
        the versions are read with the system's.

        Approved time off whose type counts as working time counts as worked time: its hours,
        multiplied by the share of its calendar days inside the window, replace the worked time
        of a fully flexible employee and are added to a scheduled employee's value for the part
        exceeding the scheduled hours over the same clipped window (R5 of batch 047).
        """
        if not self.env.user._is_internal():
            return {}
        if group_field != 'employee_id':
            return super()._gantt_progress_bar(group_field, record_ids, period_start, period_stop)
        if not record_ids or not period_start or not period_stop:
            return {}
        zone = ZoneInfo(self.env.context.get('tz') or self.env.user.tz or 'UTC')
        start = fields.Datetime.to_datetime(period_start).replace(tzinfo=UTC).astimezone(zone)
        stop = fields.Datetime.to_datetime(period_stop).replace(tzinfo=UTC).astimezone(zone)
        first_day = start.date()
        last_day = (stop - timedelta(microseconds=1)).date()
        # today is the browser's (the client sends it); the server's clock is read only when the
        # client sent nothing, and then in the browser's zone
        sent_today = self.env.context.get('hhg_today')
        today = (
            fields.Date.to_date(sent_today) if sent_today
            else fields.Date.context_today(self.with_context(tz=zone.key)))
        employees = self.env['hr.employee'].sudo().with_context(active_test=False)
        employee_list = employees.browse(record_ids)
        windows = {}
        for employee in employee_list:
            own_zone = ZoneInfo(employee.tz) if employee.tz else UTC
            windows[employee.id] = (
                own_zone,
                datetime.combine(first_day, time.min, own_zone),
                datetime.combine(last_day + timedelta(days=1), time.min, own_zone),
            )
        working_leaves = self._hhg_working_time_leaves(
            record_ids, [window[1] for window in windows.values()],
            [window[2] for window in windows.values()])
        result = {}
        for employee in employee_list:
            own_zone, date_from, date_to = windows[employee.id]
            version = employee._get_version(today)
            # an employee without a version reads the schedule of his resource
            schedule = version.resource_calendar_id if version else employee.resource_id.calendar_id
            employee_id = employee.id
            own_leaves = working_leaves.filtered(
                lambda leave, eid=employee_id: leave.employee_id.id == eid)
            if schedule._is_fully_flexible():
                hours = sum(
                    self._hhg_counted_leave_hours(leave, date_from, date_to, own_zone)
                    for leave in own_leaves)
            else:
                if schedule._is_flexible():
                    hours = self._hhg_leave_hours(employee.id, date_from, date_to)
                else:
                    hours = self._hhg_working_hours(
                        employee, first_day, last_day, date_from, date_to)
                for leave in own_leaves:
                    hours += self._hhg_working_time_excess(
                        leave, date_from, date_to, own_zone, employee)
            result[employee.id] = {'value': hours}
        return result

    @api.model
    def _hhg_working_time_leaves(self, employee_ids, window_starts, window_stops):
        """The Approved requests of a working-time type overlapping any of the windows (R5).

        One query for every employee of the page: the search covers the widest of the windows
        (their zones differ by a day at most), then each employee keeps the requests of its own
        window.
        """
        if not employee_ids or not window_starts or not window_stops:
            return self.browse()
        first = min(window_starts).astimezone(UTC).replace(tzinfo=None)
        last = max(window_stops).astimezone(UTC).replace(tzinfo=None)
        return self.env['hr.leave'].search([
            ('employee_id', 'in', list(employee_ids)),
            ('state', '=', 'validate'),
            ('work_entry_type_id.count_as', '=', 'working_time'),
            ('date_from', '<', last),
            ('date_to', '>', first),
        ])

    @api.model
    def _get_window_days_ratio(self, leave_date_from, leave_date_to, window_start, window_end, tz):
        """The share of a leave's calendar days inside the window, in the employee zone (R5).

        ``leave_date_from`` and ``leave_date_to`` are the request's bounds (naive UTC),
        ``window_start`` and ``window_end`` the window's bounds as datetimes aware in ``tz``.
        An end at midnight does not count as reaching the next day. The result is clamped
        between zero and one.
        """
        if not leave_date_from or not leave_date_to:
            return 0.0
        leave_start = leave_date_from.replace(tzinfo=UTC).astimezone(tz)
        leave_end = leave_date_to.replace(tzinfo=UTC).astimezone(tz)
        first = leave_start.date()
        # an end at midnight belongs to the day before
        end = leave_end - timedelta(microseconds=1) if leave_end.time() == time.min else leave_end
        last = end.date()
        total_days = (last - first).days + 1
        if total_days <= 0:
            return 0.0
        win_first = window_start.date()
        win_last = (window_end - timedelta(microseconds=1)).date()
        overlap_first = max(first, win_first)
        overlap_last = min(last, win_last)
        days = (overlap_last - overlap_first).days + 1
        if days <= 0:
            return 0.0
        return min(max(days / total_days, 0.0), 1.0)

    @api.model
    def _hhg_counted_leave_hours(self, leave, date_from, date_to, tz):
        """The hours of a working-time request that count in the window (R5 point 2)."""
        if not leave or leave.state != 'validate':
            return 0.0
        if leave.work_entry_type_id.count_as != 'working_time':
            return 0.0
        ratio = self._get_window_days_ratio(leave.date_from, leave.date_to, date_from, date_to, tz)
        return leave.number_of_hours * ratio

    @api.model
    def _hhg_scheduled_hours(self, employee, leave, date_from, date_to, tz):
        """The scheduled hours of ``employee`` over the leave's clipped window (R5 point 4)."""
        leave_start = leave.date_from.replace(tzinfo=UTC).astimezone(tz)
        leave_end = leave.date_to.replace(tzinfo=UTC).astimezone(tz)
        end = leave_end - timedelta(microseconds=1) if leave_end.time() == time.min else leave_end
        clipped_from = max(date_from, datetime.combine(leave_start.date(), time.min, tz))
        clipped_to = min(date_to, datetime.combine(end.date() + timedelta(days=1), time.min, tz))
        if clipped_from >= clipped_to:
            return 0.0
        version = employee._get_version(clipped_from.date())
        calendar = version.resource_calendar_id if version else employee.resource_id.calendar_id
        calendar = self.env['resource.calendar'].browse(calendar.id)
        resource = self.env['resource.resource'].browse(employee.resource_id.id)
        intervals = calendar._work_intervals_batch(
            clipped_from, clipped_to,
            resources_per_tz={tz: resource},
            compute_leaves=False,
        )[resource.id]
        return sum_intervals(intervals)

    @api.model
    def _hhg_working_time_excess(self, leave, date_from, date_to, tz, employee):
        """The working-time hours a scheduled employee gains beyond the scheduled hours (R5)."""
        counted = self._hhg_counted_leave_hours(leave, date_from, date_to, tz)
        if not counted:
            return 0.0
        scheduled = self._hhg_scheduled_hours(employee, leave, date_from, date_to, tz)
        return max(counted - scheduled, 0.0)

    @api.model
    def _hhg_leave_hours(self, employee_id, date_from, date_to):
        """The whole hours of the employee's Approved requests that overlap the window."""
        requests = self.env['hr.leave'].search([
            ('employee_id', '=', employee_id),
            ('state', '=', 'validate'),
            ('date_from', '<', date_to.astimezone(UTC).replace(tzinfo=None)),
            ('date_to', '>', date_from.astimezone(UTC).replace(tzinfo=None)),
        ])
        return sum(requests.mapped('number_of_hours'))

    @api.model
    def _hhg_working_hours(self, employee, first_day, last_day, date_from, date_to):
        """The hours the schedule counts in the window, the leaves taken off, for a (sudo) employee.

        The version in effect on each day is read by its own dates (the first one also before
        its date), the contract dates are ignored: an employee out of contract reads the hours
        of his schedule as well. An employee without a version reads the schedule of his
        resource. The company-wide leaves and the employee's validated leaves are taken off.
        The schedules and leaves are read with the user's rights; the versions with the
        system's.
        """
        calendars = self.env['resource.calendar']
        resource = self.env['resource.resource'].browse(employee.resource_id.id)
        leave_domain = [
            ('company_id', 'in', [False, employee.company_id.id]), ('count_as', '=', 'absence')]
        versions = employee.version_ids.filtered('active') or employee.version_ids
        versions = versions.sorted('date_version')
        if not versions:
            intervals = calendars.browse(employee.resource_id.calendar_id.id)._work_intervals_batch(
                date_from, date_to,
                resources_per_tz={ZoneInfo(employee._get_tz(date=date_from)): resource},
                compute_leaves=True, domain=leave_domain,
            )[resource.id]
            return sum_intervals(intervals)
        zone = date_from.tzinfo
        intervals = Intervals()
        for index, version in enumerate(versions):
            begin = date_from if index == 0 else max(
                date_from, datetime.combine(version.date_version, time.min, zone))
            end = date_to
            if index + 1 < len(versions):
                end = min(date_to, datetime.combine(
                    versions[index + 1].date_version, time.min, zone))
            if begin >= end:
                continue
            intervals |= calendars.browse(version.resource_calendar_id.id)._work_intervals_batch(
                begin, end,
                resources_per_tz={ZoneInfo(version._get_tz()): resource},
                compute_leaves=True, domain=leave_domain,
            )[resource.id]
        return sum_intervals(intervals)
