# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models
from odoo.tools.sql import SQL


class TimesheetsAnalysisReport(models.Model):
    _inherit = "timesheets.analysis.report"

    validated = fields.Boolean(
        string="Validated line",
        aggregator="bool_and",
        readonly=True,
    )
    validated_status = fields.Selection(
        selection=[("draft", "Draft"), ("validated", "Validated")],
        string="Validated Status",
        readonly=True,
    )

    @api.model
    def _select(self):
        return SQL(
            """%s,
            A.validated AS validated,
            CASE WHEN A.validated THEN 'validated' ELSE 'draft' END AS validated_status
            """,
            super()._select(),
        )
