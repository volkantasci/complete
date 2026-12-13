# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class CompleteAnalyticLine(models.Model):
    _inherit = "account.analytic.line"

    @api.model
    def grid_compute_year_range(self, anchor: str | None = None) -> dict[str, str]:
        """Return the fiscal-year window covering the grid anchor date.

        The web client calls this with the current anchor (an ISO date) when
        the yearly range of the analytic reporting grid is activated.
        When no anchor is given, today's date is used.
        """
        anchor_date = fields.Date.to_date(anchor) or fields.Date.context_today(self)
        bounds = self.env.company.compute_fiscalyear_dates(anchor_date)
        return {
            "date_from": fields.Date.to_string(bounds["date_from"]),
            "date_to": fields.Date.to_string(bounds["date_to"]),
        }