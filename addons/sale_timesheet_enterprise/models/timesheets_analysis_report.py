# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models
from odoo.tools import SQL


class TimesheetsAnalysisReport(models.Model):
    _inherit = "timesheets.analysis.report"

    billing_target = fields.Float(string="Billing Target", readonly=True)
    billing_time_target = fields.Float(string="Billing Time Target", readonly=True)

    @api.model
    def _select(self):
        return SQL(
            """%s,
            COALESCE(HE.billable_time_target, 0.0) AS billing_target,
            CASE
                WHEN COALESCE(HE.billable_time_target, 0.0) > 0.0
                THEN A.unit_amount / HE.billable_time_target * 100.0
                ELSE 0.0
            END AS billing_time_target
            """,
            super()._select(),
        )

    @api.model
    def _from(self):
        return SQL(
            "%s LEFT JOIN hr_employee HE ON HE.id = A.employee_id",
            super()._from(),
        )
