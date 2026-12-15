# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


class FieldServiceIrUiMenu(models.Model):
    _inherit = "ir.ui.menu"

    @api.model
    def _load_menus_blacklist(self):
        blacklist = list(super()._load_menus_blacklist() or [])
        user = self.env.user
        if user.has_group("planning.group_planning_user"):
            for xmlid in (
                "planning.planning_menu_my_planning_internal_user",
                "planning_field_service.planning_field_service_menu_my_planning_internal_user",
            ):
                menu = self.env.ref(xmlid, raise_if_not_found=False)
                if menu:
                    blacklist.append(menu.id)
        if user.has_group("planning.group_planning_manager"):
            for xmlid in (
                "planning.planning_menu_planning_all",
                "planning_field_service.planning_field_service_menu_all_planning",
            ):
                menu = self.env.ref(xmlid, raise_if_not_found=False)
                if menu:
                    blacklist.append(menu.id)
        return blacklist
