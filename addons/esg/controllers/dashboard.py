# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date

from dateutil.relativedelta import relativedelta
from odoo import fields, http
from odoo.exceptions import AccessError
from odoo.http import request


class EsgDashboard(http.Controller):
    @http.route("/esg/dashboard", type="jsonrpc", auth="user")
    def esg_dashboard(self, **kwargs):
        report_model = request.env["esg.carbon.emission.report"]
        if not report_model.has_access("read"):
            raise AccessError(request.env._("You do not have access to ESG emissions."))
        return self._get_dashboard_data(**kwargs)

    def _dashboard_dates(self):
        today = fields.Date.context_today(request.env.user)
        fiscal = request.env.company.compute_fiscalyear_dates(today)
        return fiscal.get("date_from"), fiscal.get("date_to"), today

    def _emission_rows(self, company_ids, d_from, d_to):
        request.env.flush_all()
        return request.env["esg.carbon.emission.report"].sudo().search(
            [
                ("company_id", "in", company_ids),
                ("date", ">=", d_from),
                ("date", "<=", d_to),
                ("esg_emission_factor_id", "!=", False),
            ]
        )

    def _sum_tonnes(self, rows):
        return sum((row.esg_emissions_value or 0.0) / 1000.0 for row in rows)

    def _month_tonnes(self, company_ids, anchor, months=12):
        labels = []
        values = []
        for offset in range(months - 1, -1, -1):
            month_start = date(anchor.year, anchor.month, 1) - relativedelta(months=offset)
            next_month = month_start + relativedelta(months=1)
            rows = self._emission_rows(company_ids, month_start, next_month - relativedelta(days=1))
            labels.append(month_start.strftime("%b %Y"))
            values.append(round(self._sum_tonnes(rows), 2))
        return labels, values

    def _get_dashboard_data(self, **kwargs):
        env = request.env
        company_ids = env.companies.ids or [env.company.id]
        start, end, today = self._dashboard_dates()
        year_rows = self._emission_rows(company_ids, start, end)
        scope_values = {"direct": 0.0, "indirect": 0.0, "indirect_others": 0.0}
        for row in year_rows:
            if row.scope in scope_values:
                scope_values[row.scope] += (row.esg_emissions_value or 0.0) / 1000.0
        scope_labels = ["Scope 1", "Scope 2", "Scope 3"]
        scope_series = [
            round(scope_values["direct"], 2),
            round(scope_values["indirect"], 2),
            round(scope_values["indirect_others"], 2),
        ]
        emissions_to_define = env["esg.carbon.emission.report"].sudo().search_count(
            [
                ("company_id", "in", company_ids),
                ("date", ">=", start),
                ("date", "<=", end),
                ("esg_emission_factor_id", "=", False),
                ("esg_emissions_value", ">=", 0),
            ]
        )
        collect_emissions_box = {
            "year": today.year,
            "labels": scope_labels,
            "values": scope_series,
            "scope_1": scope_series[0],
            "scope_2": scope_series[1],
            "scope_3": scope_series[2],
            "total": round(sum(scope_series), 2),
            "emissions_to_define": emissions_to_define,
            "chart": {
                "type": "bar",
                "data": {
                    "labels": scope_labels,
                    "datasets": [
                        {
                            "label": str(today.year),
                            "data": scope_series,
                            "backgroundColor": "#36a2eb",
                            "borderColor": "#36a2eb",
                            "borderWidth": 0,
                        }
                    ],
                },
                "options": {
                    "responsive": True,
                    "maintainAspectRatio": False,
                    "animation": False,
                    "plugins": {
                        "legend": {
                            "display": True,
                            "position": "top",
                            "labels": {
                                "boxWidth": 0,
                                "boxHeight": 0,
                                "color": "#495057",
                            },
                        }
                    },
                    "scales": {
                        "x": {
                            "grid": {"display": False},
                            "ticks": {"color": "#495057"},
                        },
                        "y": {"display": False, "beginAtZero": True},
                    },
                },
            },
        }
        labels, monthly_values = self._month_tonnes(company_ids, today, months=12)
        cumulative = []
        running = 0.0
        for value in monthly_values:
            running += value
            cumulative.append(round(running, 2))
        six_start = date(today.year, today.month, 1) - relativedelta(months=5)
        prior_six_start = six_start - relativedelta(months=6)
        recent_six = self._sum_tonnes(
            self._emission_rows(company_ids, six_start, end)
        )
        prior_six = self._sum_tonnes(
            self._emission_rows(company_ids, prior_six_start, six_start - relativedelta(days=1))
        )
        delta_six = round((recent_six - prior_six) / prior_six * 100.0, 2) if prior_six else None
        twelve_start = date(today.year, today.month, 1) - relativedelta(months=11)
        prior_year_start = twelve_start - relativedelta(months=12)
        recent_year = self._sum_tonnes(self._emission_rows(company_ids, twelve_start, end))
        prior_year = self._sum_tonnes(
            self._emission_rows(company_ids, prior_year_start, twelve_start - relativedelta(days=1))
        )
        delta_year = (
            round((recent_year - prior_year) / prior_year * 100.0, 2) if prior_year else None
        )
        carbon_analytics_box = {
            "labels": labels,
            "values": monthly_values,
            "cumulative": cumulative,
            "last_6_months": delta_six,
            "last_year": delta_year,
            "delta_6_months": delta_six,
            "delta_12_months": delta_year,
            "chart": {
                "type": "line",
                "data": {
                    "labels": labels,
                    "datasets": [
                        {
                            "label": "Cumulative emissions (tCO2e)",
                            "data": cumulative,
                            "fill": True,
                            "tension": 0.35,
                            "backgroundColor": "rgba(54, 162, 235, 0.25)",
                            "borderColor": "#36a2eb",
                            "pointBackgroundColor": "#36a2eb",
                            "pointBorderColor": "#36a2eb",
                            "borderWidth": 2,
                            "pointRadius": 3,
                        }
                    ],
                },
                "options": {
                    "responsive": True,
                    "maintainAspectRatio": False,
                    "animation": False,
                    "plugins": {"legend": {"display": False}},
                    "scales": {
                        "x": {"display": False, "grid": {"display": False}},
                        "y": {"display": False, "beginAtZero": True},
                    },
                },
            },
        }
        actions = env["esg.action"].sudo().search(
            ["|", ("company_id", "in", company_ids), ("company_id", "=", False)]
        )
        reached = len(actions.filtered(lambda action: action.has_target and action.is_reached))
        not_reached = len(
            actions.filtered(lambda action: action.has_target and not action.is_reached)
        )
        no_target = len(actions.filtered(lambda action: not action.has_target))
        actions_box = {
            "reached": reached,
            "not_reached": not_reached,
            "no_target": no_target,
            "total": len(actions),
            "labels": ["Reached", "Not Reached", "No Target Set", "Total"],
            "values": [reached, not_reached, no_target, len(actions)],
        }
        data = {
            "collect_emissions_box": collect_emissions_box,
            "carbon_analytics_box": carbon_analytics_box,
            "actions_box": actions_box,
            "collect_emissions": collect_emissions_box,
            "carbon_analytics": carbon_analytics_box,
            "actions": actions_box,
            "is_manager": env.user.has_group("esg.esg_group_manager"),
        }
        return data
