# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models

# Timesheet mutations able to change which shifts a line overlaps (W4 step 1).
_RECOMPUTE_TRIGGER_FIELDS = frozenset(
    {"date", "unit_amount", "employee_id", "project_id", "task_id"}
)


class ProjectTimesheetForecastAnalyticLine(models.Model):
    _inherit = "account.analytic.line"

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines._recompute_planning_slots()
        return lines

    def write(self, vals):
        res = super().write(vals)
        if _RECOMPUTE_TRIGGER_FIELDS.intersection(vals):
            self._recompute_planning_slots()
        return res

    def unlink(self):
        # Deleting lines must also release the progress they held on shifts.
        projects = self.mapped("project_id")
        res = super().unlink()
        if projects:
            self._recompute_planning_slots(projects=projects)
        return res

    def _recompute_planning_slots(self, projects=None):
        """Invalidate and recompute the progress of every overlapping shift.

        ``planning.slot`` progress fields cannot track analytic line changes
        through the standard dependency graph (the matching many2many is a
        computed search), so shifted lines queue an explicit recomputation of
        ``timesheet_ids``, ``effective_hours`` and ``percentage_hours`` on all
        dated shifts of the affected projects.
        """
        projects = projects if projects is not None else self.mapped("project_id")
        if not projects:
            return
        Slot = self.env["planning.slot"].sudo()
        slots = Slot.search(
            [
                ("project_id", "in", projects.ids),
                ("start_datetime", "!=", False),
                ("end_datetime", "!=", False),
            ]
        )
        if not slots:
            return
        slots._recompute_progress_from_timesheets()