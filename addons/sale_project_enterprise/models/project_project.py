# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class ProjectProject(models.Model):
    _inherit = "project.project"

    def action_real_margin(self):
        """Open the project margins with the enterprise margin grid.

        ``sale_project`` returns the Margins window action with one view
        tuple per view mode. Rebind its ``grid`` tuple to this module's
        margin grid view so the Gross Margin button renders the
        color-coded margin breakdown instead of the plain analytic grid.
        """
        res = super().action_real_margin()
        margin_grid = self.env.ref(
            "sale_project_enterprise.account_analytic_line_report_view_grid"
        )
        views = []
        has_grid = False
        for view_id, view_type in res.get("views") or []:
            if view_type == "grid":
                has_grid = True
                views.append((margin_grid.id, view_type))
            else:
                views.append((view_id, view_type))
        if not has_grid:
            views.append((margin_grid.id, "grid"))
        res["views"] = views
        return res