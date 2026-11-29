# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Gantt timeline start date and scheduling helpers on project.task."""

from __future__ import annotations

from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ProjectTask(models.Model):
    _inherit = "project.task"

    gantt_date_start = fields.Datetime(
        string="Gantt Start Date",
        tracking=True,
        index=True,
        help="Start timestamp used when displaying or scheduling this task on the Gantt timeline.",
    )

    @api.constrains("gantt_date_start", "date_deadline")
    def _check_gantt_date_window(self):
        for task in self:
            if task.gantt_date_start and task.date_deadline:
                if task.gantt_date_start > task.date_deadline:
                    raise ValidationError(
                        _("Task start date cannot be later than its deadline.")
                    )

    def action_schedule_from_deadline(self, fallback_hours: float = 8.0):
        """Derive missing Gantt Start Date backwards from Deadline and Allocated Hours."""
        scheduled = self.env["project.task"].browse()
        for task in self:
            if task.date_deadline and not task.gantt_date_start:
                span = task.allocated_hours if task.allocated_hours > 0 else fallback_hours
                task.gantt_date_start = task.date_deadline - timedelta(hours=span)
                scheduled |= task
        return scheduled

    def action_shift_schedule(self, delta_days: int):
        """Shift both start and deadline forward/backward by delta_days."""
        offset = timedelta(days=delta_days)
        for task in self:
            updates = {}
            if task.gantt_date_start:
                updates["gantt_date_start"] = task.gantt_date_start + offset
            if task.date_deadline:
                updates["date_deadline"] = task.date_deadline + offset
            if updates:
                task.write(updates)
        return True
