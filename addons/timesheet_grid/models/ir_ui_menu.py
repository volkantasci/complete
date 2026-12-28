# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class IrUiMenu(models.Model):
    _inherit = "ir.ui.menu"

    def _load_menus_blacklist(self):
        res = super()._load_menus_blacklist()
        env_su = self.env(su=True)
        user = self.env.user

        company = self.env.company
        allowed = self.env.context.get("allowed_company_ids")
        if allowed:
            company = env_su["res.company"].browse(int(allowed[0])).exists()
        if not company:
            company = env_su["res.company"].search([], limit=1)

        has_assistant = bool(user.has_group("timesheet_grid.group_timesheet_assistant"))
        uom_day = env_su.ref("uom.product_uom_day", raise_if_not_found=False)
        is_days = bool(uom_day and company and company.timesheet_encode_uom_id == uom_day)

        def _blacklist(xid):
            menu = self.env.ref(xid, raise_if_not_found=False)
            if menu and menu.id not in res:
                res.append(menu.id)

        if is_days or not has_assistant:
            for xid in (
                "timesheet_grid.menu_timesheet_assistant",
                "timesheet_grid.menu_timesheet_assistant_config",
                "timesheet_grid.menu_timesheet_assistant_rules",
                "timesheet_grid.menu_timesheet_local_assistant_rules",
            ):
                _blacklist(xid)
        else:
            # Hide flat CE Configuration menu so the expanded Configuration dropdown renders
            ce_cfg = self.env.ref(
                "hr_timesheet.hr_timesheet_menu_configuration", raise_if_not_found=False
            )
            if ce_cfg and ce_cfg.id not in res:
                res.append(ce_cfg.id)

        # Configuration root visibility (R37): the root is reserved to timesheet
        # assistants. In a days-encoded company the assistant keeps it only with
        # manager, system or debug rights; when a company enables billable-time
        # targets, the timesheet approver group also unlocks it.
        is_manager = user.has_group("hr_timesheet.group_timesheet_manager")
        is_system = user.has_group("base.group_system")
        is_debug = user.has_group("base.group_no_one")
        is_approver = user.has_group("hr_timesheet.group_hr_timesheet_approver")
        has_targets = any(
            self.env.companies.mapped("timesheet_show_rates")
        ) if "timesheet_show_rates" in company._fields else False
        root_visible = has_assistant and (
            not is_days
            or is_manager
            or is_system
            or is_debug
            or (has_targets and is_approver)
        )
        if not root_visible:
            _blacklist("timesheet_grid.menu_timesheet_config_dropdown")
        return res
