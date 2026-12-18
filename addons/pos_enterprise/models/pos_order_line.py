# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class PosOrderLine(models.Model):
    _inherit = 'pos.order.line'

    preparation_time = fields.Integer(string='Preparation Time', default=-1, readonly=True)
    service_time = fields.Integer(string='Service Time', default=-1, readonly=True)

    @api.model
    def _load_pos_preparation_data_fields(self):  # pdis
        parent = super()
        base = (
            parent._load_pos_preparation_data_fields()
            if hasattr(parent, '_load_pos_preparation_data_fields')
            else []
        )
        return list(base) + ['id', 'order_id', 'product_id', 'qty', 'note', 'customer_note', 'uuid']
