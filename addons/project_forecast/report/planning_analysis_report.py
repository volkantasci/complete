# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class ProjectForecastPlanningAnalysis(models.Model):
    _inherit = (
        "planning.analysis.report"
    )

    project_id = fields.Many2one(
        comodel_name="project.project",
        string="Project",
        readonly=True,
    )
    task_id = fields.Many2one(
        comodel_name="project.task",
        string="Task",
        readonly=True,
    )

    def _select(self) -> str:
        # Expose the shift's project/task links as view columns; the pivot and
        # graph engines then group and drill down on them directly. Complete's
        # base ``_group_by()`` emits no GROUP BY (one row per shift), so it
        # needs no extension here.
        return super()._select() + (
            ", s.project_id AS project_id,"
            " s.task_id AS task_id"
        )