# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, models


class ProjectTimesheetForecastProject(models.Model):
    _inherit = "project.project"

    # Dependencies merge across the MRO; this adds the forecast total coming
    # from ``project_forecast`` on top of the shipped Community triggers.
    @api.depends("total_forecast_time")
    def _compute_timesheet_stat_values(self):
        """Show ``effective / planned <UoM>`` once forecast shifts exist (R17).

        Projects carrying scheduled planning shifts compare recorded timesheet
        time against the planned forecast instead of the manual allocation,
        exposing ``stat_success_rate`` and an overrun sub-label whenever the
        success rate passes 100%. Every other project keeps the shipped
        Community behaviour untouched.
        """
        forecast_projects = self.filtered(
            lambda project: project.total_forecast_time > 0 and project.timesheet_encode_uom_id
        )
        remaining = self - forecast_projects
        if remaining:
            super(ProjectTimesheetForecastProject, remaining)._compute_timesheet_stat_values()
        hour_uom = self.env.ref("uom.product_uom_hour")
        for project in forecast_projects:
            uom = project.timesheet_encode_uom_id
            ratio = hour_uom.factor / uom.factor
            planned_hours = project.total_forecast_time * ratio
            logged_hours = project.total_timesheet_time
            if not planned_hours:
                continue
            rate = round(100 * logged_hours / planned_hours)
            project.stat_success_rate = rate
            project.stat_timesheet_value = _(
                "%(effective)s / %(planned)s %(uom_name)s",
                effective=round(logged_hours),
                planned=round(planned_hours),
                uom_name=uom.name,
            )
            if rate <= 100:
                project.stat_extra_time_value = False
                continue
            overrun = round(100 * (logged_hours - planned_hours) / planned_hours)
            project.stat_extra_time_value = _("+%(rate)s%%", rate=overrun)

    def action_project_forecast_from_project(self) -> dict:
        """Keep the project binding alive across schedule view switches."""
        act = super().action_project_forecast_from_project()
        context = dict(act.get("context") or {})
        # Bind the project onto grouped/pivot renderings of the schedule so
        # the button stays scoped to this project's shifts in every view.
        context.setdefault("planning_expand_project", 1)
        context.setdefault("search_default_group_by_project", 1)
        act["context"] = context
        return act