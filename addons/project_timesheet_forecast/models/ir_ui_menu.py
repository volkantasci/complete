# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class ProjectTimesheetForecastIrUiMenu(models.Model):
    _inherit = "ir.ui.menu"

    def _load_menus_blacklist(self):
        # The Planning & Timesheets Analysis report compares planning data
        # with HR cost/time data, so it stays hidden from every user who does
        # not hold BOTH the Planning Manager and the Timesheet Approver groups
        # (A19 scenario 2), even though its parent menu only gates managers.
        res = super()._load_menus_blacklist()
        user = self.env.user
        has_both = user.has_group("planning.group_planning_manager") and user.has_group(
            "hr_timesheet.group_hr_timesheet_approver"
        )
        if not has_both:
            menu = self.env.ref(
                "project_timesheet_forecast.menu_project_timesheet_forecast_report_analysis",
                raise_if_not_found=False,
            )
            if menu and menu.id not in res:
                res.append(menu.id)
        return res