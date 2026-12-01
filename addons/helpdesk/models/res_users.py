# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from odoo import fields, models


class ResUsers(models.Model):
    _inherit = "res.users"

    helpdesk_target_closed = fields.Integer(
        string="Target Tickets to Close",
        default=1,
        user_writeable=True,
    )
    helpdesk_target_rating = fields.Float(
        string="Target Customer Rating",
        default=4.5,
        user_writeable=True,
    )
    helpdesk_target_success = fields.Float(
        string="Target SLA Success Rate",
        default=85.0,
        user_writeable=True,
    )

    _target_closed_not_zero = models.Constraint(
        "CHECK(helpdesk_target_closed > 0)",
        "Daily target closed tickets must be strictly positive.",
    )
    _target_rating_not_zero = models.Constraint(
        "CHECK(helpdesk_target_rating > 0)",
        "Daily target customer rating must be strictly positive.",
    )
    _target_success_not_zero = models.Constraint(
        "CHECK(helpdesk_target_success > 0)",
        "Daily target SLA success rate must be strictly positive.",
    )

    def _get_working_user_interval(self, start_dt, end_dt):
        """Return effective working intervals per user within [start_dt, end_dt]."""
        result = {}
        Resource = self.env["resource.resource"].sudo()
        resources = Resource.search([("user_id", "in", self.ids), ("active", "=", True)])
        res_by_user = {}
        for r in resources:
            res_by_user.setdefault(r.user_id.id, r)

        for user in self:
            resource = res_by_user.get(user.id)
            calendar = (
                (resource.calendar_id if resource else False)
                or user.company_id.resource_calendar_id
                or self.env.company.resource_calendar_id
            )
            if not calendar:
                result[user.id] = [(start_dt, end_dt)]
                continue
            tz_name = (
                (resource.tz if resource else False)
                or user.tz
                or getattr(calendar, "tz", False)
                or user.company_id.partner_id.tz
                or "UTC"
            )
            try:
                tz = ZoneInfo(tz_name)
            except Exception:
                tz = ZoneInfo("UTC")
            s_aware = start_dt.replace(tzinfo=ZoneInfo("UTC")).astimezone(tz)
            e_aware = end_dt.replace(tzinfo=ZoneInfo("UTC")).astimezone(tz)
            if resource:
                intervals_map = calendar._work_intervals_batch(
                    s_aware, e_aware, resources_per_tz={tz: resource}, compute_leaves=True
                )
                intervals = list(intervals_map.get(resource.id, ()))
            else:
                intervals_map = calendar._work_intervals_batch(
                    s_aware, e_aware, compute_leaves=True
                )
                intervals = list(intervals_map.get(False, ()))
            result[user.id] = intervals
        return result

    def _get_working_users_per_first_working_day(self):
        """Group users into ordered tiers by their earliest upcoming working day (7-day window)."""
        if not self:
            return []
        now_utc = fields.Datetime.now()
        end_utc = now_utc + timedelta(days=7)
        intervals_by_user = self._get_working_user_interval(now_utc, end_utc)

        buckets = {}
        fallback = self.env["res.users"]
        for user in self:
            ivs = intervals_by_user.get(user.id) or []
            if not ivs:
                fallback |= user
                continue
            first_start = ivs[0][0]
            first_day = first_start.date() if isinstance(first_start, datetime) else now_utc.date()
            buckets.setdefault(first_day, self.env["res.users"])
            buckets[first_day] |= user

        tiers = [buckets[day] for day in sorted(buckets)]
        if fallback:
            tiers.append(fallback)
        return tiers
