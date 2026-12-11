# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class IrUiMenu(models.Model):
    _inherit = "ir.ui.menu"

    def _load_menus_blacklist(self):
        res = super()._load_menus_blacklist()
        company = self.env.sudo().company
        uom_day = self.env.ref("uom.product_uom_day", raise_if_not_found=False)
        is_days = bool(uom_day and company.timesheet_encode_uom_id == uom_day)
        has_assistant = self.env.user.has_group("timesheet_grid.group_timesheet_assistant")

        if is_days or not has_assistant:
            for xid in (
                "timesheet_grid.menu_timesheet_assistant",
                "timesheet_grid.menu_timesheet_config_dropdown",
                "timesheet_grid.menu_timesheet_assistant_rules",
                "timesheet_grid.menu_timesheet_local_assistant_rules",
            ):
                menu = self.env.ref(xid, raise_if_not_found=False)
                if menu:
                    res.append(menu.id)
        else:
            # Hide flat CE Configuration menu so the expanded Configuration dropdown renders
            ce_cfg = self.env.ref(
                "hr_timesheet.hr_timesheet_menu_configuration", raise_if_not_found=False
            )
            if ce_cfg:
                res.append(ce_cfg.id)
        return res
