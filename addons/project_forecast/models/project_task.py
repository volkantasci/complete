# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class ProjectForecastTask(models.Model):
    _inherit = "project.task"

    scheduled_datetime = fields.Datetime(
        string="Scheduled",
        compute="_compute_task_schedule_start",
        groups="planning.group_planning_user",
        help="Earliest upcoming shift start across this task and its sub-tasks.",
    )

    def _compute_task_schedule_start(self):
        Slot = self.env["planning.slot"].sudo()
        today = fields.Date.context_today(self)
        start_of_today = f"{today} 00:00:00"
        for task in self:
            if not task.id:
                task.scheduled_datetime = False
                continue
            task_ids = (task | task.child_ids).ids
            upcoming = Slot.search(
                [
                    ("task_id", "in", task_ids),
                    ("end_datetime", ">=", start_of_today),
                ],
                order="start_datetime asc",
                limit=1,
            )
            if upcoming:
                task.scheduled_datetime = upcoming.start_datetime
                continue
            past = Slot.search(
                [
                    ("task_id", "in", task_ids),
                    ("end_datetime", "<", start_of_today),
                ],
                order="start_datetime desc",
                limit=1,
            )
            task.scheduled_datetime = past.start_datetime if past else False

    def action_get_project_forecast_by_user(self) -> dict:
        """Open the employee schedule focused on this task and its sub-tasks."""
        self.ensure_one()
        act = self.env["ir.actions.actions"]._for_xml_id(
            "project_forecast.project_forecast_action_schedule_by_employee"
        )
        act["domain"] = [("task_id", "in", (self | self.child_ids).ids)]
        return act