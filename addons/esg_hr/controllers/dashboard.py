# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import http
from odoo.addons.esg.controllers.dashboard import EsgDashboard
from odoo.http import request


class EsgHrDashboard(EsgDashboard,):
    @http.route()
    def esg_dashboard(self, **kwargs):
        return super().esg_dashboard(**kwargs)

    def _sex_parity_chart_scheme(self):
        ir_http = request.env["ir.http"]
        getter = getattr(ir_http, "color_scheme", None)
        scheme = getter() if callable(getter) else None
        if scheme not in ("light", "dark"):
            scheme = request.httprequest.cookies.get("color_scheme") if request else None
        return "dark" if scheme == "dark" else "light"

    def _get_dashboard_data(self, **kwargs):
        data = super()._get_dashboard_data(**kwargs)
        env = request.env
        if not env.user.has_group("hr.group_hr_user"):
            return data
        company_ids = env.companies.ids or [env.company.id]
        report_model = env["esg.employee.report"].sudo()
        counts = {"male": 0, "female": 0, False: 0}
        for sex, count in report_model._read_group(
            [("company_id", "in", company_ids)], ["sex"], ["__count"]
        ):
            if sex in ("male", "female"):
                counts[sex] = count
            else:
                counts[False] += count
        labels = ["Female", "Male", "None"]
        values = [counts["female"], counts["male"], counts[False]]
        pay_gap = env["esg.employee.report"].get_overall_pay_gap()
        pay_gap_value = pay_gap if isinstance(pay_gap, (int, float)) else None
        pay_gap_display = (
            f"{pay_gap_value:.2f}%" if pay_gap_value is not None else env._("n/a")
        )
        is_dark = self._sex_parity_chart_scheme() == "dark"
        text_color = "#E5E7EB" if is_dark else "#374151"
        border_color = "#24262E" if is_dark else "#FFFFFF"
        tooltip_background = "#24262E" if is_dark else "#FFFFFF"
        tooltip_text = "#F3F4F6" if is_dark else "#1F2937"
        chart = {
            "type": "pie",
            "data": {
                "labels": labels,
                "datasets": [
                    {
                        "label": env._("Employees"),
                        "data": values,
                        "backgroundColor": ["#FF6384", "#36A2EB", "#4BC0C0"],
                        "borderColor": border_color,
                        "borderWidth": 2,
                        "hoverOffset": 6,
                    }
                ],
            },
            "options": {
                "responsive": True,
                "maintainAspectRatio": False,
                "layout": {"padding": 6},
                "plugins": {
                    "legend": {
                        "display": True,
                        "position": "right",
                        "labels": {
                            "color": text_color,
                            "padding": 14,
                            "boxWidth": 14,
                            "boxHeight": 14,
                        },
                    },
                    "tooltip": {
                        "backgroundColor": tooltip_background,
                        "titleColor": tooltip_text,
                        "bodyColor": tooltip_text,
                        "borderColor": text_color,
                        "borderWidth": 1,
                    },
                },
            },
        }
        data["sex_parity_box"] = {
            "labels": labels,
            "values": values,
            "total": sum(values),
            "pay_gap": pay_gap_value,
            "pay_gap_display": pay_gap_display,
            "chart": chart,
        }
        return data
