# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    timesheet_show_rates = fields.Boolean(  # targets toggle
        string="Billable Time Targets",  # label
        help="Enable monthly billable time targets and rate indicators on timesheets.",
    )
    timesheet_show_leaderboard = fields.Boolean(  # leaderboard toggle
        string="Billable Time Leaderboard",  # label
        help="Show the billable hours leaderboard on My Timesheets.",
    )

    @api.model
    def _get_leaderboard_data(self, period_start, period_end):  # ranking rows
        start = fields.Date.to_date(period_start)
        stop = fields.Date.to_date(period_end)
        employees = self.env["hr.employee"].sudo().search(
            [("company_id", "in", self.env.companies.ids)]
        )
        ranking = []
        for emp in employees:
            worked = sum(
                self.env["account.analytic.line"]
                .sudo()
                .search(
                    [
                        ("employee_id", "=", emp.id),
                        ("project_id", "!=", False),
                        ("date", ">=", start),
                        ("date", "<=", stop),
                    ]
                )
                .mapped("unit_amount")
            )
            if worked <= 0.0:
                continue
            target = float(emp.billable_time_target or 0.0)
            rate = (worked / target * 100.0) if target else 0.0
            ranking.append(
                {
                    "employee_id": emp.id,
                    "employee_name": emp.name,
                    "hours": round(worked, 2),
                    "target": round(target, 2),
                    "rate": round(rate, 2),
                    "company_id": emp.company_id.id,
                }
            )
        ranking.sort(key=lambda item: item["hours"], reverse=True)
        return ranking

    @api.model
    def get_timesheet_ranking_data(self, period_start, period_end, fetch_tip=False):  # wire payload
        ranking = self._get_leaderboard_data(period_start, period_end)
        data = {
            "ranking": ranking[:3],
            "all_ranking": ranking,
            "period_start": fields.Date.to_string(fields.Date.to_date(period_start)),
            "period_end": fields.Date.to_string(fields.Date.to_date(period_end)),
            "show_leaderboard": bool(self.env.company.timesheet_show_leaderboard),
        }
        if fetch_tip:
            data["tip"] = self.env["hr.timesheet.tip"]._get_random_tip()
        return data
