# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class FieldServiceIrActionsReport(models.Model):
    _inherit = "ir.actions.report"

    def _render_qweb_pdf(self, report_ref, res_ids=None, data=None):
        report = self._get_report(report_ref)
        if report.report_name == "planning_field_service.worksheet_custom":
            data = dict(data or {})
            data.setdefault("report_type", "pdf")
            self = self.with_context(field_service_report=True)
        return super()._render_qweb_pdf(report_ref, res_ids=res_ids, data=data)  # pdf render
