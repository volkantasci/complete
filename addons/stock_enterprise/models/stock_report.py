# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models, tools
from odoo.tools import SQL

TRANSFER_DIRECTIONS = [
    ("incoming", "Vendors"),
    ("outgoing", "Customers"),
    ("internal", "Internal"),
]

MOVE_PROGRESS_STATES = [
    ("draft", "New"),
    ("waiting", "Waiting Another Move"),
    ("confirmed", "Waiting"),
    ("partially_available", "Partially Available"),
    ("assigned", "Available"),
    ("done", "Done"),
    ("cancel", "Cancelled"),
]


class WarehouseTransferReport(models.Model):
    _name = "stock.report"
    _description = "Warehouse Transfer Performance"
    _auto = False
    _rec_name = "id"
    _order = "date_done desc, id desc"

    date_done = fields.Datetime(string="Completed On", readonly=True)
    creation_date = fields.Datetime(string="Created On", readonly=True)
    scheduled_date = fields.Datetime(string="Scheduled On", readonly=True)
    delay = fields.Float(
        string="Delay (Days)",
        digits=(16, 2),
        aggregator="avg",
        readonly=True,
    )
    cycle_time = fields.Float(
        string="Cycle Time (Days)",
        digits=(16, 2),
        aggregator="avg",
        readonly=True,
    )
    is_late = fields.Boolean(string="Late", readonly=True)
    is_backorder = fields.Boolean(string="Backorder", readonly=True)
    picking_type_code = fields.Selection(
        selection=TRANSFER_DIRECTIONS,
        string="Direction",
        readonly=True,
    )
    operation_type_id = fields.Many2one(
        comodel_name="stock.picking.type",
        string="Operation Type",
        readonly=True,
    )
    picking_id = fields.Many2one(
        comodel_name="stock.picking",
        string="Transfer",
        readonly=True,
    )
    partner_id = fields.Many2one(
        comodel_name="res.partner",
        string="Partner",
        readonly=True,
    )
    product_id = fields.Many2one(
        comodel_name="product.product",
        string="Product",
        readonly=True,
    )
    categ_id = fields.Many2one(
        comodel_name="product.category",
        string="Product Category",
        readonly=True,
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        readonly=True,
    )
    picking_name = fields.Char(string="Transfer Reference", readonly=True)
    reference = fields.Char(string="Reference", readonly=True)
    state = fields.Selection(
        selection=MOVE_PROGRESS_STATES,
        string="Status",
        readonly=True,
    )
    product_qty = fields.Float(string="Quantity", readonly=True)

    @api.depends("reference", "product_id")
    def _compute_display_name(self):
        for row in self:
            label = row.reference or ""
            if row.product_id:
                product_name = row.product_id.display_name
                label = f"{label} - {product_name}" if label else product_name
            row.display_name = label or str(row.id)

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
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(
            SQL(
                "CREATE OR REPLACE VIEW %s AS (%s %s %s)",
                SQL.identifier(self._table),
                self._select(),
                self._from(),
                self._where(),
            )
        )
