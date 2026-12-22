# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import fields, models
from odoo.tools import SQL


class HelpdeskTicketReportAnalysis(models.Model):  # clean-room bridge
    _inherit = "helpdesk.ticket.report.analysis"

    sale_order_id = fields.Many2one(
        "sale.order",
        string="Sales Order",
        readonly=True,
        groups="sales_team.group_sale_salesman,account.group_account_invoice",
    )

    def _select(self):
        return SQL(
            "%s, ticket.sale_order_id AS sale_order_id",
            super()._select(),
        )
