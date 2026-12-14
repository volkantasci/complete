# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class ProjectForecastProject(models.Model):
    _inherit = "project.project"

    planning_slot_ids = fields.One2many(
        comodel_name="planning.slot",
        inverse_name="project_id",
        string="Planning Shifts",
        copy=False,
    )
    total_forecast_time = fields.Integer(
        string="Planned Hours",
        compute="_compute_total_forecast_time",
        help="Rounded total of allocated hours across the project's dated planning shifts.",
    )

    @api.depends("planning_slot_ids.allocated_hours")
    def _compute_total_forecast_time(self):
        Slot = self.env["planning.slot"]
        for project in self:
            data = Slot._read_group(
                [
                    ("project_id", "=", project.id),
                    ("start_datetime", "!=", False),
                    ("end_datetime", "!=", False),
                ],
                [],
                ["allocated_hours:sum"],
            )
            total = data[0][0] if data else 0.0
            # Half-up rounding so 32.5 reported hours read as 33 planned hours.
            project.total_forecast_time = int((total or 0.0) + 0.5)

    @api.constrains("company_id")
    def _check_company_id(self):
        for project in self:
            if not project.company_id:
                continue
            foreign = project.planning_slot_ids.filtered(
                lambda s, comp=project.company_id: s.company_id
                and s.company_id != comp
            )
            if foreign:
                raise UserError(
                    _(
                        "You cannot change the company of this project because "
                        "planning shifts linked to it belong to another company. "
                        "Reassign or align those shifts first."
                    )
                )

    def action_project_forecast_from_project(self):
        """Open the project's planned shifts focused on the earliest upcoming date."""
        self.ensure_one()
        act = self.env["ir.actions.actions"]._for_xml_id(
            "project_forecast.project_forecast_action_from_project"
        )
        today = fields.Date.context_today(self)
        focus = self.date_start or today
        upcoming = self.env["planning.slot"].sudo().search(
            [
                ("project_id", "=", self.id),
                ("start_datetime", ">=", fields.Datetime.now()),
            ],
            order="start_datetime asc",
            limit=1,
        )
        if upcoming:
            focus = upcoming.start_datetime.date()
        # Replace the action context wholesale with concrete values (the XML
        # action's active_id references are resolved here).
        act["context"] = {
            "default_project_id": self.id,
            "planning_expand_resource": 1,
            "default_start_date": str(focus),
            "default_stop_date": str(focus + timedelta(days=7)),
        }
        return act