# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models
from odoo.tools import date_utils


class SpreadsheetAccountMetadataMixin(models.AbstractModel):
    _inherit = "spreadsheet.mixin"

    def _compute_fiscal_year_window(self, company):
        """Resolve ISO start and end dates for the active company's current fiscal year."""
        if not company or not company.fiscalyear_last_day or not company.fiscalyear_last_month:
            return None
        reference_date = fields.Date.context_today(self)
        start_dt, end_dt = date_utils.get_fiscal_year(
            reference_date,
            day=company.fiscalyear_last_day,
            month=int(company.fiscalyear_last_month),
        )
        return fields.Date.to_string(start_dt), fields.Date.to_string(end_dt)

    def _get_spreadsheet_metadata(self, access_token=None):
        payload = super()._get_spreadsheet_metadata(access_token=access_token)
        bounds = self._compute_fiscal_year_window(self.env.company)
        if bounds:
            payload["current_fiscal_year_start"] = bounds[0]
            payload["current_fiscal_year_end"] = bounds[1]
        return payload
