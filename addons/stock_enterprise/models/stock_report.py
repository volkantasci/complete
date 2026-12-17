# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models, tools  # stock-ent
from odoo.tools import SQL  # stock-ent

TRANSFER_DIRECTIONS = [
    ("incoming", "Vendors"),
    ("outgoing", "Customers"),  # stock-ent
    ("internal", "Internal"),
]

MOVE_PROGRESS_STATES = [
    ("draft", "New"),
    ("waiting", "Waiting Another Move"),  # stock-ent
    ("confirmed", "Waiting"),
    ("partially_available", "Partially Available"),  # stock-ent
    ("assigned", "Available"),  # stock-ent
    ("done", "Done"),
    ("cancel", "Cancelled"),
]


class WarehouseTransferReport(models.Model):  # stock-ent
    _name = "stock.report"
    _description = "Warehouse Transfer Performance"  # stock-ent
    _auto = False
    _rec_name = "id"
    _order = "date_done desc, id desc"  # stock-ent

    date_done = fields.Datetime(string="Completed On", readonly=True)  # stock-ent
    creation_date = fields.Datetime(string="Created On", readonly=True)  # stock-ent
    scheduled_date = fields.Datetime(string="Scheduled On", readonly=True)  # stock-ent
    delay = fields.Float(
        string="Delay (Days)",
        digits=(16, 2),
        aggregator="avg",
        readonly=True,
    )
    cycle_time = fields.Float(  # stock-ent
        string="Cycle Time (Days)",  # stock-ent
        digits=(16, 2),
        aggregator="avg",
        readonly=True,
    )
    is_late = fields.Boolean(string="Late", readonly=True)  # stock-ent
    is_backorder = fields.Boolean(string="Backorder", readonly=True)  # stock-ent
    picking_type_code = fields.Selection(  # stock-ent
        selection=TRANSFER_DIRECTIONS,  # stock-ent
        string="Direction",
        readonly=True,
    )
    operation_type_id = fields.Many2one(  # stock-ent
        comodel_name="stock.picking.type",  # stock-ent
        string="Operation Type",
        readonly=True,
    )
    picking_id = fields.Many2one(  # stock-ent
        comodel_name="stock.picking",  # stock-ent
        string="Transfer",
        readonly=True,
    )
    partner_id = fields.Many2one(  # stock-ent
        comodel_name="res.partner",  # stock-ent
        string="Partner",
        readonly=True,
    )
    product_id = fields.Many2one(  # stock-ent
        comodel_name="product.product",  # stock-ent
        string="Product",
        readonly=True,
    )
    categ_id = fields.Many2one(  # stock-ent
        comodel_name="product.category",  # stock-ent
        string="Product Category",  # stock-ent
        readonly=True,
    )
    company_id = fields.Many2one(  # stock-ent
        comodel_name="res.company",  # stock-ent
        string="Company",
        readonly=True,
    )
    picking_name = fields.Char(string="Transfer Reference", readonly=True)  # stock-ent
    reference = fields.Char(string="Reference", readonly=True)  # stock-ent
    state = fields.Selection(
        selection=MOVE_PROGRESS_STATES,  # stock-ent
        string="Status",
        readonly=True,
    )
    product_qty = fields.Float(string="Quantity", readonly=True)  # stock-ent

    @api.depends("reference", "product_id")
    def _compute_display_name(self):  # stock-ent
        for row in self:
            label = row.reference or ""  # stock-ent
            if row.product_id:
                product_name = row.product_id.display_name  # stock-ent
                label = f"{label} - {product_name}" if label else product_name  # stock-ent
            row.display_name = label or str(row.id)  # stock-ent

    def _select(self):
        return SQL(
            """
            SELECT
                sm.id AS id,
                sp.date_done AS date_done,
                sp.create_date AS creation_date,
                sp.scheduled_date AS scheduled_date,
                ROUND(
                    (EXTRACT(EPOCH FROM (sp.date_done - sp.scheduled_date)) / 86400.0)::numeric,
                    2
                ) AS delay,
                ROUND(
                    (EXTRACT(EPOCH FROM (sp.date_done - sp.create_date)) / 86400.0)::numeric,
                    2
                ) AS cycle_time,
                CASE
                    WHEN sp.date_done IS NOT NULL
                        AND sp.scheduled_date IS NOT NULL
                        AND sp.date_done > sp.scheduled_date
                        AND ROUND(
                            (EXTRACT(EPOCH FROM
                                (sp.date_done - sp.scheduled_date)) / 86400.0)::numeric,
                            2
                        ) > 0
                    THEN TRUE
                    ELSE FALSE
                END AS is_late,
                (sp.backorder_id IS NOT NULL) AS is_backorder,
                spt.code AS picking_type_code,
                spt.id AS operation_type_id,
                sp.id AS picking_id,
                sp.partner_id AS partner_id,
                sm.product_id AS product_id,
                pt.categ_id AS categ_id,
                sp.company_id AS company_id,
                sp.name AS picking_name,
                COALESCE(NULLIF(sm.reference, ''), sp.name) AS reference,
                sm.state AS state,
                sm.product_qty AS product_qty
            """,
        )

    def _from(self):
        return SQL(
            """
            FROM stock_move sm
                JOIN stock_picking sp ON sp.id = sm.picking_id
                JOIN stock_picking_type spt ON spt.id = sp.picking_type_id
                JOIN product_product pp ON pp.id = sm.product_id
                JOIN product_template pt ON pt.id = pp.product_tmpl_id
                LEFT JOIN product_category pc ON pc.id = pt.categ_id
            """,
        )

    def _where(self):
        return SQL(
            """
            WHERE pt.is_storable IS TRUE
            """,
        )

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)  # stock-ent
        self.env.cr.execute(
            SQL(
                "CREATE OR REPLACE VIEW %s AS (%s %s %s)",  # stock-ent
                SQL.identifier(self._table),  # stock-ent
                self._select(),
                self._from(),
                self._where(),
            )
        )
