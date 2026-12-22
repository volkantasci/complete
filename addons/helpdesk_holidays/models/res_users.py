# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import UTC

from odoo import fields, models
from odoo.tools.intervals import Intervals


class ResUsers(models.Model):
    _inherit = "res.users"

    def _get_working_user_interval(self, start_dt, end_dt):
        intervals_by_user = super()._get_working_user_interval(start_dt, end_dt)
        if not self:
            return intervals_by_user
        leaves = (
            self.env["hr.leave"]
            .sudo()
            .search(
                [
                    ("employee_id.user_id", "in", self.ids),
                    ("state", "not in", ("refuse", "cancel")),
                    ("date_from", "!=", False),
                    ("date_to", "!=", False),
                    ("date_from", "<", end_dt),
                    ("date_to", ">", start_dt),
                ]
            )
        )
        leaves_by_user = {}
        for leave in leaves:
            user_id = leave.employee_id.user_id.id
            if not user_id:
                continue
            leaves_by_user.setdefault(user_id, self.env["hr.leave"].sudo())
            leaves_by_user[user_id] |= leave

        for user in self:
            base_intervals = list(intervals_by_user.get(user.id) or [])
            if not base_intervals:
                continue
            user_leaves = leaves_by_user.get(user.id)
            if not user_leaves:
                intervals_by_user[user.id] = base_intervals
                continue
            tzinfo = base_intervals[0][0].tzinfo
            leave_intervals = []
            for leave in user_leaves:
                date_from = fields.Datetime.to_datetime(leave.date_from)
                date_to = fields.Datetime.to_datetime(leave.date_to)
                if (not date_from) or (not date_to):
                    continue
                if tzinfo is not None:
                    date_from = date_from.replace(tzinfo=UTC).astimezone(tzinfo)
                    date_to = date_to.replace(tzinfo=UTC).astimezone(tzinfo)
                leave_intervals.append((date_from, date_to, frozenset()))
            working_intervals = Intervals(base_intervals)
            if leave_intervals:
                working_intervals = working_intervals - Intervals(leave_intervals)
            intervals_by_user[user.id] = list(working_intervals)
        return intervals_by_user
