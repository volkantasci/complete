# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, models


class FieldServiceStockProject(models.Model):
    _inherit = "project.project"

    def _fsm_get_timesheets_project(self):
        self.ensure_one()
        return self if self.allow_timesheets else False

    def action_view_field_service_interventions(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Interventions"),
            "res_model": "planning.slot",
            "view_mode": "list,kanban,form",
            "domain": [("company_id", "in", self.env.companies.ids)],
        }
