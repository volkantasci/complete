# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import http
from odoo.addons.esg.controllers.report import EsgReportController


def _is_empty_value(value):
    if value is None or value == "":
        return True
    return hasattr(value, "__html__") and not str(value)


class EsgHrReportController(EsgReportController,):
    @http.route()
    def esg_report(
        self, root_article, include_child_articles=None, include_pdf=None, **kwargs
    ):
        return super().esg_report(
            root_article,
            include_child_articles=include_child_articles,
            include_pdf=include_pdf,
            **kwargs,
        )

    def _get_report_data(self, report):
        data = super()._get_report_data(report)
        hr_method = getattr(report, "_get_knowledge_report_hr_data", None)
        if not callable(hr_method):
            return data
        for payload in (hr_method(False), hr_method(True)):
            for key, value in payload.items():
                if key not in data or _is_empty_value(data.get(key)):
                    data[key] = value
        return data
