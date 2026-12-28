# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class IrUiMenu(models.Model):
    _inherit = "ir.ui.menu"

    def _load_menus_blacklist(self):
        result = super()._load_menus_blacklist()
        user = self.env.user
        companies = self.env.companies
        has_targets = any(companies.mapped("timesheet_show_rates"))
        show_leaderboard = self.env.company.timesheet_show_leaderboard
        is_hr_user = user.has_group("hr.group_hr_user")

        def _blacklist(xid):
            menu = self.env.ref(xid, raise_if_not_found=False)
            if menu and menu.id not in result:
                result.append(menu.id)

        if not has_targets:
            # No company tracks billable-time targets: the Billable Time entries
            # are not reachable, including for assistants who keep the root.
            for xid in (
                "sale_timesheet_enterprise.menu_timesheet_billable_time",
                "sale_timesheet_enterprise.menu_edit_billable_time_target",
                "sale_timesheet_enterprise.menu_hr_employee_billable_time_targets",
                "sale_timesheet_enterprise.menu_hr_timesheet_tip",
            ):
                _blacklist(xid)
            return result

        if not show_leaderboard:
            _blacklist("sale_timesheet_enterprise.menu_hr_timesheet_tip")
        if is_hr_user:
            _blacklist("sale_timesheet_enterprise.menu_edit_billable_time_target")
        else:
            _blacklist("sale_timesheet_enterprise.menu_hr_employee_billable_time_targets")
        return result
