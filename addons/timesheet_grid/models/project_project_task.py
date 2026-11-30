# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


class ProjectProject(models.Model):
    _name = "project.project"
    _inherit = ["project.project", "timesheet.grid.mixin"]

    def get_allocated_hours_field(self):
        return "allocated_hours"

    def get_worked_hours_fields(self):
        return ["total_timesheet_time"]

    @api.model
    def name_search(self, name="", domain=None, operator="ilike", limit=100):
        res = super().name_search(name=name, domain=domain, operator=operator, limit=limit)
        if not self.env.context.get("timesheet_timer_search") or not res:
            return res
        recent_ids = self.env["account.analytic.line"]._get_recently_used_records(
            "project_id", limit=8
        )
        if not recent_ids:
            return res
        order_map = {pid: idx for idx, pid in enumerate(recent_ids)}
        return sorted(
            res, key=lambda pair: (0 if pair[0] in order_map else 1, order_map.get(pair[0], 999))
        )


class ProjectTask(models.Model):
    _name = "project.task"
    _inherit = ["project.task", "timesheet.grid.mixin"]

    def get_allocated_hours_field(self):
        return "allocated_hours"

    def get_worked_hours_fields(self):
        return ["effective_hours", "subtask_effective_hours"]

    @api.model
    def get_additional_groups(self, domain, specification, limit=5):
        tasks = self.search(
            domain or [], order="priority desc, write_date desc, id desc", limit=limit
        )
        return tasks.web_read(specification)

    @api.model
    def name_search(self, name="", domain=None, operator="ilike", limit=100):
        res = super().name_search(name=name, domain=domain, operator=operator, limit=limit)
        if not self.env.context.get("timesheet_timer_search") or not res:
            return res
        recent_ids = self.env["account.analytic.line"]._get_recently_used_records(
            "task_id", limit=8
        )
        if not recent_ids:
            return res
        order_map = {tid: idx for idx, tid in enumerate(recent_ids)}
        return sorted(
            res, key=lambda pair: (0 if pair[0] in order_map else 1, order_map.get(pair[0], 999))
        )

    @api.onchange("project_id")
    def _onchange_project_id(self):
        if (
            self._origin
            and self.project_id
            and not getattr(self, "is_template", False)
            and not self.project_id.allow_timesheets
        ):
            draft_ts = self._origin.timesheet_ids.filtered(lambda t: not t.validated)
            if draft_ts:
                return {
                    "warning": {
                        "title": self.env._("Timesheets Disabled on Target Project"),
                        "message": self.env._(
                            "This task has draft timesheets that will remain linked to its "
                            "previous project because the selected project has timesheets disabled."
                        ),
                    }
                }
        return None
