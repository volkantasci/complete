# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class AccountAnalyticLine(models.Model):
    _inherit = "account.analytic.line"

    @api.model
    def grid_compute_year_range(self, anchor):
        """Return the fiscal-year window covering the grid anchor date.

        The web client calls this with the current anchor (an ISO date) when
        the user switches the analytic reporting grid to the yearly range.
        The returned window drives the monthly columns of the grid, so it
        always follows the company's fiscal year rather than the calendar
        year. When no anchor is given, today's date is used.
        """
        anchor_date = fields.Date.to_date(anchor) or fields.Date.context_today(self)
        res = self.env.company.compute_fiscalyear_dates(anchor_date)
        return {
            "date_from": fields.Date.to_string(res["date_from"]),
            "date_to": fields.Date.to_string(res["date_to"]),
        }