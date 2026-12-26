# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


class MaintWsReport(models.AbstractModel):
    _name = "report.maintenance_worksheet.maintenance_worksheet"
    _description = "Maintenance Request Worksheet Report"

    @api.model
    def _get_report_values(self, docids, data=None):
        Requests = self.env["maintenance.request"]
        requests = Requests.browse(docids)
        requests.check_access("read")
        requests = Requests.sudo().browse(docids)
        return {
            "doc_ids": docids,
            "doc_model": "maintenance.request",
            "docs": requests,
            "data": data or {},
        }
