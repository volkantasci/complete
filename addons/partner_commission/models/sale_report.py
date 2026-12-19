# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class SaleReport(models.Model):
    _inherit = "sale.report"

    referrer_id = fields.Many2one(
        comodel_name="res.partner",
        string="Referrer",
        readonly=True,
    )
    commission_plan_id = fields.Many2one(
        comodel_name="commission.plan",
        string="Commission Plan",
        readonly=True,
    )

    def _select_dict(self, table):
        select = super()._select_dict(table)
        select.update(
            {
                "referrer_id": table.order_id.referrer_id,
                "commission_plan_id": table.order_id.commission_plan_id,
            }
        )
        return select

    def _groupby_list(self, table):
        groupby = super()._groupby_list(table)
        groupby.extend(
            [
                table.order_id.referrer_id,
                table.order_id.commission_plan_id,
            ]
        )
        return groupby
