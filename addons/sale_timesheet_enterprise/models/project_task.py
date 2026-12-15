# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from collections import defaultdict

from odoo import api, fields, models


class ProjectTask(models.Model):
    _inherit = "project.task"

    portal_remaining_hours = fields.Float(
        string="Portal Remaining Time",
        compute="_compute_project_sharing_timesheets",
        compute_sudo=True,
    )
    portal_effective_hours = fields.Float(
        string="Portal Time Spent",
        compute="_compute_project_sharing_timesheets",
        compute_sudo=True,
    )
    portal_total_hours_spent = fields.Float(
        string="Portal Total Time Spent",
        compute="_compute_project_sharing_timesheets",
        compute_sudo=True,
    )
    portal_subtask_effective_hours = fields.Float(
        string="Portal Sub-tasks Time Spent",
        compute="_compute_project_sharing_timesheets",
        compute_sudo=True,
    )
    portal_progress = fields.Float(
        string="Portal Progress",
        compute="_compute_project_sharing_timesheets",
        compute_sudo=True,
    )

    @api.depends(
        "allocated_hours",
        "portal_timesheet_ids.unit_amount",
        "child_ids.portal_timesheet_ids.unit_amount",
    )
    def _compute_project_sharing_timesheets(self):  # portal hours
        per_task = defaultdict(float)
        lines = self.env["account.analytic.line"].sudo()
        timesheet_ids = self.portal_timesheet_ids
        if timesheet_ids and self.ids:
            rows = lines._read_group(
                [("id", "in", timesheet_ids.ids)],
                ["task_id"],
                ["unit_amount:sum"],
            )
            per_task = {task.id: float(total or 0.0) for task, total in rows if task}
        for task in self:
            effective = per_task.get(task.id, 0.0)
            subtask_effective = sum(
                per_task.get(child.id, 0.0) for child in task.child_ids
            )
            total_spent = effective + subtask_effective
            allocated = float(task.allocated_hours or 0.0)
            task.portal_effective_hours = round(effective, 2)
            task.portal_subtask_effective_hours = round(subtask_effective, 2)
            task.portal_total_hours_spent = round(total_spent, 2)
            task.portal_remaining_hours = round(allocated - total_spent, 2)
            task.portal_progress = (
                round(total_spent / allocated, 2) if allocated > 0 else 0.0
            )

    @api.model
    def _gantt_progress_bar(self, group_field, record_ids, period_start, period_stop):
        if group_field == "sale_line_id":
            return self._gantt_progress_bar_sale_line_id(
                record_ids, period_start, period_stop
            )
        return super()._gantt_progress_bar(
            group_field, record_ids, period_start, period_stop
        )

    @api.model
    def _gantt_progress_bar_sale_line_id(self, record_ids, period_start, period_stop):
        if not record_ids:
            return {}
        tasks = self.sudo().search([("sale_line_id", "in", record_ids)])
        bars = {}
        for line_id in record_ids:
            line_tasks = tasks.filtered(lambda task, lid=line_id: task.sale_line_id.id == lid)
            allocated = sum(line_tasks.mapped("allocated_hours"))
            worked = sum(line_tasks.mapped("effective_hours"))
            bars[line_id] = {
                "value": round(worked, 2),
                "max_value": round(allocated, 2),
            }
        return bars
