# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class IrUiMenu(models.Model):
    _inherit = "ir.ui.menu"

    def _load_menus_blacklist(self):
        result = super()._load_menus_blacklist()
        env_su = self.env(su=True)
        user = self.env.user
        company_ids = self.env.context.get("allowed_company_ids") or []
        companies = env_su["res.company"].browse(company_ids) if company_ids else self.env.companies
        show_rates = any(companies.mapped("timesheet_show_rates")) or any(
            env_su["res.company"].search([]).mapped("timesheet_show_rates")
        )
        show_leaderboard = any(companies.mapped("timesheet_show_leaderboard"))
        is_hr_user = user.has_group("hr.group_hr_user")
        uom_day = env_su.ref("uom.product_uom_day", raise_if_not_found=False)
        is_days = bool(
            uom_day
            and any(
                comp.timesheet_encode_uom_id == uom_day for comp in companies
            )
        )
        if not show_rates or is_days:
            for xid in (
                "sale_timesheet_enterprise.menu_timesheet_billable_time",
                "sale_timesheet_enterprise.menu_edit_billable_time_target",
                "sale_timesheet_enterprise.menu_hr_employee_billable_time_targets",
                "sale_timesheet_enterprise.menu_hr_timesheet_tip",
            ):
                menu = self.env.ref(xid, raise_if_not_found=False)
                if menu and menu.id not in result:
                    result.append(menu.id)
            return result
        if not show_leaderboard:
            menu = self.env.ref(
                "sale_timesheet_enterprise.menu_hr_timesheet_tip",
                raise_if_not_found=False,
            )
            if menu:
                result.append(menu.id)
        if is_hr_user:
            menu = self.env.ref(
                "sale_timesheet_enterprise.menu_edit_billable_time_target",
                raise_if_not_found=False,
            )
            if menu and menu.id not in result:
                result.append(menu.id)
        else:
            menu = self.env.ref(
                "sale_timesheet_enterprise.menu_hr_employee_billable_time_targets",
                raise_if_not_found=False,
            )
            if menu and menu.id not in result:
                result.append(menu.id)
        return result
