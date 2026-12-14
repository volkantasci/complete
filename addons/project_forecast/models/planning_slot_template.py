# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class ProjectForecastShiftTemplate(models.Model):
    _inherit = "planning.slot.template"

    # Enforce company consistency on the new project/task links below.
    _check_company_auto = True

    project_id = fields.Many2one(
        comodel_name="project.project",
        string="Project",
        check_company=True,
        copy=True,
        ondelete="set null",
        domain=lambda self: [("is_template", "=", False)],
        help="Project this template pre-fills on generated shifts.",
    )
    task_id = fields.Many2one(
        comodel_name="project.task",
        string="Task",
        check_company=True,
        copy=True,
        ondelete="set null",
        domain=lambda self: [("is_template", "=", False)],
        help="Task this template pre-fills on generated shifts.",
    )

    # ------------------------------------------------------------------
    # Company / project / task synchronisation
    # ------------------------------------------------------------------
    @api.depends("role_id", "project_id")
    def _eval_template_company(self):
        for tpl in self:
            if tpl.project_id and tpl.project_id.company_id:
                tpl.company_id = tpl.project_id.company_id
            elif not tpl.company_id and self.env.context.get("default_company_id"):
                tpl.company_id = self.env.context["default_company_id"]

    def _get_company(self):
        """Company the template belongs to (the linked project's company first)."""
        self.ensure_one()
        return self.project_id.company_id or self.company_id or self.env.company

    @api.onchange("project_id")
    def _onchange_project_id(self):
        for tpl in self:
            if tpl.project_id:
                tpl.company_id = tpl.project_id.company_id or tpl.company_id
                if tpl.task_id and tpl.task_id.project_id != tpl.project_id:
                    tpl.task_id = False
            elif tpl.task_id:
                tpl.task_id = False

    @api.onchange("task_id")
    def _onchange_task_id(self):
        for tpl in self:
            if tpl.task_id:
                tpl.project_id = tpl.task_id.project_id or tpl.project_id
                if tpl.project_id:
                    tpl.company_id = tpl.project_id.company_id or tpl.company_id

    # ------------------------------------------------------------------
    # Display name & search
    # ------------------------------------------------------------------
    @api.depends(
        "start_time",
        "end_time",
        "duration_days",
        "role_id.name",
        "project_id.name",
        "task_id.name",
    )
    def _compute_display_name(self):
        super()._compute_display_name()
        for tpl in self:
            if tpl.project_id or tpl.task_id:
                label = " - ".join(filter(None, [tpl.project_id.name, tpl.task_id.name]))
                tpl.display_name = f"{tpl.display_name} [{label}]"

    @api.model
    def name_search(self, name="", domain=None, operator="ilike", limit=100):
        dom = list(domain or [])
        if name:
            dom = [
                "|",
                "|",
                "|",
                ("name", operator, name),
                ("role_id.name", operator, name),
                ("project_id.name", operator, name),
                ("task_id.name", operator, name),
            ] + dom
        recs = self.search(dom, limit=limit)
        return [(r.id, r.display_name) for r in recs]