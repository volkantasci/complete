# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
def pre_init_hook(env):
    """Ensure the Timesheets root menu is active before installing Grid extensions."""
    root_menu = env.ref("hr_timesheet.timesheet_menu_root", raise_if_not_found=False)
    if root_menu and not root_menu.active:
        root_menu.sudo().write({"active": True})


def post_init_hook(env):
    """Initialize reminder next-dates on existing companies and default rounding params."""
    icp = env["ir.config_parameter"].sudo()
    if not icp.get_str("timesheet_grid.timesheet_min_duration"):
        icp.set_int("timesheet_grid.timesheet_min_duration", 15)
    if not icp.get_str("timesheet_grid.timesheet_rounding"):
        icp.set_int("timesheet_grid.timesheet_rounding", 15)

    companies = env["res.company"].sudo().search([])
    companies._recompute_timesheet_reminder_dates()


def uninstall_hook(env):
    """Restore Community user rule and remove grid view bindings cleanly on uninstall."""
    ce_rule = env.ref("hr_timesheet.timesheet_line_rule_user", raise_if_not_found=False)
    if ce_rule and not ce_rule.active:
        ce_rule.sudo().write({"active": True})

    for action_xid in (
        "hr_timesheet.act_hr_timesheet_line",
        "hr_timesheet.timesheet_action_all",
        "hr_timesheet.timesheet_action_from_employee",
    ):
        action = env.ref(action_xid, raise_if_not_found=False)
        if not action:
            continue
        modes = [
            m.strip()
            for m in (action.view_mode or "").split(",")
            if m.strip() and m.strip() != "grid"
        ]
        action.sudo().write({"view_mode": ",".join(modes) if modes else "list,form"})
        action.sudo().view_ids.filtered(lambda av: av.view_mode == "grid").unlink()
