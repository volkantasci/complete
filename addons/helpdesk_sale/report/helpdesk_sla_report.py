# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import fields, models
from odoo.tools import SQL


class HelpdeskSLAReportAnalysis(models.Model):
    _inherit = "helpdesk.sla.report.analysis"

    sale_order_id = fields.Many2one(
        "sale.order",
        string="Sales Order",
        readonly=True,
        groups="sales_team.group_sale_salesman,account.group_account_invoice",
    )

    def _select(self):
        return SQL(
            "%s, T.sale_order_id AS sale_order_id",
            super()._select(),
        )
