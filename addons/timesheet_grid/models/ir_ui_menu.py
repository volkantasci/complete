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
        # R13: resolve the day unit identifier through the model-data conversion helper
        # (no record when the unit is absent), and compare against the company unit id.
        day_unit_id = env_su["ir.model.data"]._xmlid_to_res_id(
            "uom.product_uom_day", raise_if_not_found=False
        )
        is_days = bool(
            day_unit_id
            and company
            and company.timesheet_encode_uom_id
            and company.timesheet_encode_uom_id.id == day_unit_id
        )

        def _blacklist(xid):
            # R13: missing external identifiers resolve to no record (false id) instead
            # of raising; the result is appended unconditionally and the menu loader
            # ignores the empty identifier, so no installed menu is hidden.
            menu_id = self.env["ir.model.data"]._xmlid_to_res_id(
                xid, raise_if_not_found=False
            )
            if menu_id not in res:
                res.append(menu_id)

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
            _blacklist("hr_timesheet.hr_timesheet_menu_configuration")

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
