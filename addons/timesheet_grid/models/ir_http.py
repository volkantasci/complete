# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class IrHttp(models.AbstractModel):
    _inherit = "ir.http"

    def _timesheet_systray_payload(self):
        """Build systray employee summary and today's timesheet entries for the current user."""
        user = self.env.user
        emp = user.employee_id.sudo()
        if not emp:
            return False, []
        today = fields.Date.context_today(self)
        today_str = fields.Date.to_string(today)
        cal = emp.resource_calendar_id or emp.company_id.resource_calendar_id
        fully_flex = bool(not cal or cal._is_fully_flexible())
        daily_hours = 0.0
        if not fully_flex:
            if cal._is_flexible():
                daily_hours = float(cal.hours_per_day or 0.0)
            else:
                daily_map = emp.get_daily_working_hours(today_str, today_str).get(emp.id, {})
                daily_hours = float(daily_map.get(today_str, cal.hours_per_day or 0.0))

        emp_data = {
            "id": emp.id,
            "name": emp.name,
            "daily_working_hours": round(daily_hours, 4),
            "is_fully_flexible": fully_flex,
        }

        lines = self.env["account.analytic.line"].search(
            [
                ("user_id", "=", user.id),
                ("project_id", "!=", False),
                ("date", "=", today),
            ],
            order="create_date desc, id desc",
        )
        today_list = [
            {
                "id": ln.id,
                "name": ln.name if ln.name and ln.name != "/" else "",
                "project_id": [ln.project_id.id, ln.project_id.display_name]
                if ln.project_id
                else False,
                "task_id": [ln.task_id.id, ln.task_id.display_name] if ln.task_id else False,
                "unit_amount": round(float(ln.unit_amount or 0.0), 4),
                "validated": bool(ln.validated),
                "date": fields.Date.to_string(ln.date),
            }
            for ln in lines
        ]
        return emp_data, today_list

    @api.model
    def lazy_session_info(self):
        info = super().lazy_session_info()
        user = self.env.user
        if not user or not user._is_internal():
            return info

        has_ts_group = user.has_group("hr_timesheet.group_hr_timesheet_user")
        company = self.env.company
        uom_day = self.env.ref("uom.product_uom_day", raise_if_not_found=False)
        is_days = bool(uom_day and company.timesheet_encode_uom_id == uom_day)
        emp = user.employee_id.sudo()
        has_any_employee = bool(
            self.env["hr.employee"]
            .sudo()
            .with_context(active_test=False)
            .search_count([])
        )
        # R10: the systray stays available on a fresh database (no employee yet), and is
        # hidden when the database holds employees but the user has none.
        show_systray = bool(has_ts_group and not is_days and (emp or not has_any_employee))
        show_assistant = bool(
            show_systray and user.has_group("timesheet_grid.group_timesheet_assistant")
        )

        info["display_timesheets_systray"] = show_systray
        info["display_timesheets_assistant"] = show_assistant
        if show_systray:
            emp_data, today_list = self._timesheet_systray_payload()
            Line = self.env["account.analytic.line"]
            fav_proj_id = Line._get_favorite_project_id(emp.id) if emp else False
            fav_proj = (
                self.env["project.project"].browse(fav_proj_id).exists() if fav_proj_id else False
            )
            info["timesheet_systray_employee_data"] = emp_data
            info["timesheet_rounding_values"] = Line._get_rounding_values()
            info["timesheet_default_values"] = {
                "employee_id": emp.id if emp else False,
                "project_id": [fav_proj.id, fav_proj.display_name] if fav_proj else False,
            }
            info["timesheets_today"] = today_list
            info["timesheet_timer_fields"] = ["name", "project_id", "task_id", "unit_amount"]
        return info
