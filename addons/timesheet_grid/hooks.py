# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only


def post_init_hook(env):
    """Prepend editable grid views onto the standard My/All Timesheets window actions."""
    bindings = [
        ("hr_timesheet.act_hr_timesheet_line", "timesheet_grid.complete_timesheet_grid_view_my"),
        ("hr_timesheet.timesheet_action_all", "timesheet_grid.complete_timesheet_grid_view_all"),
    ]
    ActView = env["ir.actions.act_window.view"].sudo()
    for action_xmlid, view_xmlid in bindings:
        action = env.ref(action_xmlid, raise_if_not_found=False)
        grid_view = env.ref(view_xmlid, raise_if_not_found=False)
        if not action or not grid_view:
            continue
        modes = [m.strip() for m in (action.view_mode or "").split(",") if m.strip()]
        if "grid" in modes:
            modes.remove("grid")
        action.sudo().write({"view_mode": ",".join(["grid", *modes])})
        existing = ActView.search([
            ("act_window_id", "=", action.id),
            ("view_mode", "=", "grid"),
        ], limit=1)
        if existing:
            existing.write({"view_id": grid_view.id, "sequence": 1})
        else:
            ActView.create({
                "act_window_id": action.id,
                "view_id": grid_view.id,
                "view_mode": "grid",
                "sequence": 1,
            })
