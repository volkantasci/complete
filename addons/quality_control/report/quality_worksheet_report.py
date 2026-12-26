# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


class QualityCheckWorksheetReport(models.AbstractModel):
    _name = "report.quality_control.report_quality_check"
    _description = "Quality Check Worksheet Report"

    @api.model
    def _get_report_values(self, docids, data=None):
        """Checks read with the current user's rights, worksheet data elevated.

        Rendering the report requires read access on the checks being printed:
        a user without it (a portal user, for instance) gets the standard
        access error and no content. Once read access is granted, the checks
        and their related worksheet data are resolved with elevated access so
        the printout keeps its content for authorised users.
        """
        checks = self.env["quality.check"].browse(docids)
        checks.check_access("read")
        elevated = checks.sudo()
        return {
            "doc_ids": docids,
            "doc_model": "quality.check",
            "docs": elevated,
            "data": data or {},
        }
