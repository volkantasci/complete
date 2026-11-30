# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, http
from odoo.http import request


class TimesheetGridController(http.Controller):
    @http.route("/timesheet_grid/timesheet_systray_user_data", type="jsonrpc", auth="user")
    def timesheet_systray_user_data(self):
        """Return current employee summary and today's timesheet rows for systray popover."""
        emp_data, today_list = request.env["ir.http"]._timesheet_systray_payload()
        rounding = request.env["account.analytic.line"]._get_rounding_values()
        return {
            "employee_data": emp_data,
            "timesheets_today": today_list,
            "rounding_values": rounding,
            "display_assistant": bool(
                request.env.user.has_group("timesheet_grid.group_timesheet_assistant")
            ),
        }

    @http.route("/timesheet_grid/get_timer_start_time", type="jsonrpc", auth="user")
    def get_timer_start_time(self):
        """Return seconds elapsed since today's most recently created timesheet (or 0)."""
        today = fields.Date.context_today(request.env.user)
        last_line = request.env["account.analytic.line"].search(
            [
                ("user_id", "=", request.env.user.id),
                ("project_id", "!=", False),
                ("date", "=", today),
            ],
            order="create_date desc, id desc",
            limit=1,
        )
        if not last_line or not last_line.create_date:
            return {"seconds": 0}
        now = fields.Datetime.now()
        delta = max(0, int((now - last_line.create_date).total_seconds()))
        return {"seconds": delta}
