# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from . import models, report


def _uninstall_hook(env):
    """Restore base Planning entry points when Project Planning is removed."""
    menu = env.ref("planning.planning_menu_schedule_by_resource", raise_if_not_found=False)
    if menu:
        base_action = env.ref(
            "planning.planning_action_schedule_by_resource", raise_if_not_found=False
        )
        if base_action and menu.action != base_action:
            menu.sudo().write({"action": f"ir.actions.act_window,{base_action.id}"})
    # Re-activate the shipped permissive template rule we deactivated on install,
    # plus the legacy Enterprise-named rule when a database still carries it.
    for rule_xid in (
        "planning.access_planning_slot_template_user",
        "planning.planning_slot_template_rule_user",
    ):
        rule = env.ref(rule_xid, raise_if_not_found=False)
        if rule and not rule.active:
            rule.sudo().write({"active": True})