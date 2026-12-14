# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, time, timedelta

from odoo import fields, models


class ResUsers(models.Model):
    _inherit = 'res.users'

    # Reverse relation feeding the Gantt assignee rows and the scheduling hooks.
    task_ids = fields.Many2many(
        'project.task',
        'project_task_user_rel',
        'user_id',
        'task_id',
        string='Tasks',
        copy=False,
    )

    def _get_project_task_resource(self):
        """Resource backing this user's task planning.

        Empty by default; HR bridges override it to return the employee's
        resource so calendars, leaves and working periods resolve per person.
        """
        return self.env['resource.resource']

    def _get_calendars_validity_within_period(self, start, end):
        """Calendars whose attendances can schedule this user over ``[start, end]``.

        Calendars bound to one of the user's own resources come first; the
        company default calendars close the list when none applies.
        """
        self.ensure_one()
        if not start or not end:
            return self.env['resource.calendar']
        resource = self._get_project_task_resource()
        if resource:
            own_cals = resource.sudo().mapped('calendar_id').filtered(bool)
            if own_cals:
                return own_cals
        fallback = self.company_id.resource_calendar_id or self.env.company.resource_calendar_id
        return fallback or self.env['resource.calendar']

    def _get_valid_work_intervals(self, start, end, calendars=None):
        """Working instants of this user between ``start`` and ``end``.

        Returns sorted, merged ``(start_datetime, stop_datetime)`` pairs covering
        the times the user can actually work: the attendance patterns of the
        valid calendars, minus approved time off. Without any calendar the whole
        window counts as available so planning never stalls on missing setup.
        """
        self.ensure_one()
        if not start or not end or end <= start:
            return []
        start = fields.Datetime.to_datetime(start)
        end = fields.Datetime.to_datetime(end)
        if calendars is None:
            calendars = self._get_calendars_validity_within_period(start, end)
        if not calendars:
            return [(start, end)]
        intervals = []
        for calendar in calendars:
            intervals.extend(self._attendance_intervals(calendar, start, end))
        merged = self._merge_intervals(intervals, start, end)
        if not merged:
            # Calendars without any attendance leave the whole window available
            # instead of locking planning down to zero working hours.
            merged = [(start, end)]
        holes = self._leave_intervals(start, end)
        return self._subtract_intervals(merged, holes) if holes else merged

    def _gantt_manager_capacity(self, start, stop):
        """Working hours this user can spend between ``start`` and ``stop``.

        The instant sums ride the same calendar resolution as the scheduling
        hooks above — the user's own resource first, the company calendars as
        the fallback — so a manager bar and the tasks it counts agree on what
        "available" means.
        """
        self.ensure_one()
        return sum(
            (interval_stop - interval_start).total_seconds() / 3600.0
            for interval_start, interval_stop in self._get_valid_work_intervals(start, stop)
        )

    # ------------------------------------------------------------------ helpers

    def _attendance_intervals(self, calendar, start, end):
        """Attendance windows of ``calendar`` clipped to the period, day by day."""
        weekdays = {
            int(att.dayofweek) for att in calendar.attendance_ids if att.dayofweek
        }
        intervals = []
        day = start.date()
        last = (end - timedelta(seconds=1)).date() if end > start else start.date()
        while day <= last:
            if not weekdays or (day.weekday() in weekdays):
                day_start = datetime.combine(day, time.min)
                day_atts = calendar.attendance_ids.filtered(
                    lambda a, d=day: not a.dayofweek or int(a.dayofweek) == d.weekday()
                )
                duration_atts = day_atts.filtered(lambda a: getattr(a, 'duration_based', False))
                fixed_atts = day_atts - duration_atts
                if duration_atts:
                    total_dur = sum(
                        float(getattr(a, 'duration_hours', 0.0) or 0.0)
                        for a in duration_atts
                    )
                    cursor = max(0.0, 12.0 - total_dur / 2.0)
                    for att in duration_atts:
                        dur = float(getattr(att, 'duration_hours', 0.0) or 0.0)
                        win_start = max(day_start + timedelta(hours=cursor), start)
                        win_stop = min(day_start + timedelta(hours=cursor + dur), end)
                        cursor += dur
                        if win_stop > win_start:
                            intervals.append((win_start, win_stop))
                for att in fixed_atts:
                    win_start = max(day_start + timedelta(hours=float(att.hour_from)), start)
                    win_stop = min(day_start + timedelta(hours=float(att.hour_to)), end)
                    if win_stop > win_start:
                        intervals.append((win_start, win_stop))
            day += timedelta(days=1)
        return intervals

    def _leave_intervals(self, start, end):
        """Time-off windows of this user's resource inside the period."""
        resource = self._get_project_task_resource()
        if not resource:
            return []
        leaves = self.env['resource.calendar.leaves'].search([
            ('resource_id', 'in', resource.ids),
            ('date_from', '<', end),
            '|', ('date_to', '=', False), ('date_to', '>=', start),
        ])
        return [
            (max(fields.Datetime.to_datetime(leaf.date_from), start),
             min(fields.Datetime.to_datetime(leaf.date_to) if leaf.date_to else end, end))
            for leaf in leaves
        ]

    @staticmethod
    def _merge_intervals(intervals, start, end):
        clipped = sorted((max(s, start), min(e, end)) for s, e in intervals if e > s)
        merged = []
        for cur_start, cur_stop in clipped:
            if merged and cur_start <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], cur_stop))
            else:
                merged.append((cur_start, cur_stop))
        return merged

    @staticmethod
    def _subtract_intervals(intervals, holes):
        result = []
        for cur_start, cur_stop in intervals:
            pieces = [(cur_start, cur_stop)]
            for hole_start, hole_stop in holes:
                next_pieces = []
                for piece_start, piece_stop in pieces:
                    if hole_stop <= piece_start or hole_start >= piece_stop:
                        next_pieces.append((piece_start, piece_stop))
                        continue
                    if piece_start < hole_start:
                        next_pieces.append((piece_start, hole_start))
                    if hole_stop < piece_stop:
                        next_pieces.append((hole_stop, piece_stop))
                pieces = next_pieces
            result.extend(pieces)
        return result