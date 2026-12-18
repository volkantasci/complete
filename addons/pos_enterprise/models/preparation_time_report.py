# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models
from odoo.tools import SQL


class PreparationTimeReport(models.Model):  # pdis
    _name = 'preparation.time.report'
    _description = 'Preparation Time Report'
    _auto = False
    _order = 'create_date desc, id desc'
    _depends = {
        'pos.order.line': ['preparation_time', 'qty', 'write_date', 'order_id', 'product_id'],
        'pos.order': ['date_order', 'config_id', 'company_id'],
        'pos.config': ['id'],
    }

    preparation_time = fields.Float(string='Preparation Time', readonly=True)
    avg_preparation_time = fields.Float(
        string='Average Preparation Time', aggregator='avg', readonly=True,
    )
    order_hour = fields.Char(string='Order Hour', readonly=True)
    create_date = fields.Datetime(string='Create Date', readonly=True)
    pos_config_id = fields.Many2one('pos.config', string='Point of Sale', readonly=True)
    product_id = fields.Many2one('product.product', string='Product', readonly=True)
    order_id = fields.Many2one('pos.order', string='Order', readonly=True)
    qty = fields.Float(string='Quantity', readonly=True)
    company_id = fields.Many2one('res.company', string='Company', readonly=True)

    @property
    def _table_sql(self):
        fields_to_flush = []
        for model_name, field_names in self._depends.items():
            model = self.env[model_name]
            fields_to_flush.extend(
                model._fields[fname] for fname in field_names
            )
        return SQL('(%s)', self._select(), to_flush=fields_to_flush)

    def _select(self):
        user_tz = self.env.context.get('tz') or self.env.user.tz or 'UTC'  # pdis
        return SQL(
            """
            SELECT
                pol.id AS id,
                pol.preparation_time AS preparation_time,
                pol.preparation_time AS avg_preparation_time,
                to_char(
                    date_trunc('hour', pol.write_date AT TIME ZONE 'UTC' AT TIME ZONE %(tz)s),
                    'HH24:00'
                ) AS order_hour,
                po.date_order AS create_date,
                po.config_id AS pos_config_id,
                pol.product_id AS product_id,
                po.id AS order_id,
                pol.qty AS qty,
                po.company_id AS company_id
            FROM pos_order_line pol
            JOIN pos_order po ON po.id = pol.order_id
            JOIN pos_config pc ON pc.id = po.config_id
            WHERE pol.preparation_time >= 0
              AND pol.qty > 0
            """,
            tz=user_tz,
        )

    def init(self):
        self.env.cr.execute(
            SQL('CREATE OR REPLACE VIEW %s AS (%s)', SQL.identifier(self._table), self._select())
        )
