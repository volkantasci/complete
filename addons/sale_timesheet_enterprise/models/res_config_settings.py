# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    invoiced_timesheet = fields.Selection(
        selection=[
            ("all", "All recorded timesheets"),
            ("approved", "Validated timesheets only"),
        ],
        string="Timesheet Invoicing Policy",
        default="all",
        config_parameter="sale.invoiced_timesheet",
        help="Choose whether all recorded timesheets or only validated timesheets are invoiced.",
    )
    timesheet_show_rates = fields.Boolean(  # targets toggle
        string="Billable Time Targets",  # label
        related="company_id.timesheet_show_rates",  # company toggle
        readonly=False,
    )
    timesheet_show_leaderboard = fields.Boolean(  # leaderboard toggle
        string="Billable Time Leaderboard",  # label
        related="company_id.timesheet_show_leaderboard",  # company toggle
        readonly=False,
    )

    @api.model
    def get_values(self):
        res = super().get_values()
        res["invoiced_timesheet"] = (
            self.env["ir.config_parameter"].sudo().get_str("sale.invoiced_timesheet")
            or "all"
        )
        return res

    def set_values(self):
        previous_policy = (
            self.env["ir.config_parameter"].sudo().get_str("sale.invoiced_timesheet")
            or "all"
        )
        super().set_values()
        new_policy = (
            self.env["ir.config_parameter"].sudo().get_str("sale.invoiced_timesheet")
            or "all"
        )
        if new_policy != previous_policy:
            self._recompute_timesheet_invoicing_policy()

    def _recompute_timesheet_invoicing_policy(self):
        candidates = (
            self.env["sale.order.line"]
            .sudo()
            .search([("state", "=", "sale")])
        )
        lines = candidates.filtered(
            lambda line: line.product_id._is_delivered_timesheet()
            and line.qty_delivered_method == "timesheet"
        )
        if lines:
            lines._compute_qty_delivered()
            lines._compute_qty_to_invoice()
            lines._compute_invoice_status()
