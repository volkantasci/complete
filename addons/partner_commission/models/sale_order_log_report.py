# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models
from odoo.tools import SQL


class SaleOrderLogReport(models.Model):
    _inherit = "sale.order.log.report"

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

    @property
    def _table_sql(self) -> SQL:
        base_table = super()._table_sql
        return SQL(
            "(SELECT base_sql.*, so.referrer_id AS referrer_id, "
            "so.commission_plan_id AS commission_plan_id "
            "FROM %s base_sql JOIN sale_order so ON so.id = base_sql.order_id)",
            base_table,
        )
