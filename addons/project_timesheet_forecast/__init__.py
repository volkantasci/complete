# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from . import models, report


def _uninstall_hook(env):
    """Restore base Planning entry points when Timesheet and Planning is removed."""
    menu = env.ref("planning.planning_menu_schedule_by_role", raise_if_not_found=False)
    if menu:
        base_action = env.ref(
            "planning.planning_action_schedule_by_role", raise_if_not_found=False
        )
        if base_action and menu.action != base_action:
            menu.sudo().write({"action": f"ir.actions.act_window,{base_action.id}"})