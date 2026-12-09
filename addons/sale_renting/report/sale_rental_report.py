# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models, tools

REPORT_ORDER_STATES = [
    ("draft", "Draft Quotation"),
    ("sent", "Quotation Sent"),
    ("sale", "Sales Order"),
    ("cancel", "Cancelled"),
]


class SaleRentalAnalysisReport(models.Model):
    _name = "sale.rental.report"
    _description = "Rental Analysis Report"
    _auto = False
    _rec_name = "order_id"
    _order = "date desc"

    date = fields.Date(string="Date", readonly=True)
    order_id = fields.Many2one(comodel_name="sale.order", string="Order #", readonly=True)
    product_id = fields.Many2one(comodel_name="product.product", string="Product", readonly=True)
    product_tmpl_id = fields.Many2one(
        comodel_name="product.template", string="Product Template", readonly=True
    )
    categ_id = fields.Many2one(
        comodel_name="product.category", string="Product Category", readonly=True
    )
    product_uom_id = fields.Many2one(comodel_name="uom.uom", string="Unit", readonly=True)
    partner_id = fields.Many2one(comodel_name="res.partner", string="Customer", readonly=True)
    user_id = fields.Many2one(comodel_name="res.users", string="Salesperson", readonly=True)
    company_id = fields.Many2one(comodel_name="res.company", string="Company", readonly=True)
    currency_id = fields.Many2one(comodel_name="res.currency", string="Currency", readonly=True)
    state = fields.Selection(selection=REPORT_ORDER_STATES, string="Status", readonly=True)
    quantity = fields.Float(string="Daily Ordered Qty", readonly=True)
    qty_delivered = fields.Float(string="Daily Picked-Up Qty", readonly=True)
    qty_returned = fields.Float(string="Daily Returned Qty", readonly=True)
    price = fields.Float(string="Daily Amount", readonly=True)

    def _query(self) -> str:
        return """
            SELECT
                ROW_NUMBER() OVER (ORDER BY sol.id, series.day_val)::bigint AS id,
                series.day_val::date AS date,
                so.id AS order_id,
                sol.product_id AS product_id,
                pt.id AS product_tmpl_id,
                pt.categ_id AS categ_id,
                sol.product_uom_id AS product_uom_id,
                so.partner_id AS partner_id,
                so.user_id AS user_id,
                so.company_id AS company_id,
                so.currency_id AS currency_id,
                so.state AS state,
                sol.product_uom_qty * lu.factor / NULLIF(tu.factor, 0) AS quantity,
                sol.qty_delivered * lu.factor / NULLIF(tu.factor, 0) AS qty_delivered,
                sol.qty_returned * lu.factor / NULLIF(tu.factor, 0) AS qty_returned,
                sol.price_subtotal
                    / GREATEST((so.rental_return_date::date - so.rental_start_date::date) + 1, 1)
                    AS price
            FROM sale_order_line sol
            INNER JOIN sale_order so ON so.id = sol.order_id
            INNER JOIN product_product pp ON pp.id = sol.product_id
            INNER JOIN product_template pt ON pt.id = pp.product_tmpl_id
            INNER JOIN uom_uom lu ON lu.id = sol.product_uom_id
            INNER JOIN uom_uom tu ON tu.id = pt.uom_id
            CROSS JOIN LATERAL generate_series(
                so.rental_start_date::date,
                so.rental_return_date::date,
                INTERVAL '1 day'
            ) AS series(day_val)
            WHERE sol.is_rental IS TRUE
              AND sol.display_type IS NULL
              AND so.rental_start_date IS NOT NULL
              AND so.rental_return_date IS NOT NULL
        """

    def init(self) -> None:
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(f"CREATE OR REPLACE VIEW {self._table} AS ({self._query()})")
