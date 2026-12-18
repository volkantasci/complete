# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


class PosOrder(models.Model):  # pos-rpd
    _inherit = 'pos.order'

    @api.model
    def _load_pos_preparation_data_fields(self):
        parent = super()
        if hasattr(parent, '_load_pos_preparation_data_fields'):
            base = parent._load_pos_preparation_data_fields()
        else:
            base = []
        return list(base) + ['table_id', 'customer_count']

    def _prep_table_refresh_fields(self):
        return ('table_id', 'floating_order_name')  # pos-rpd

    def write(self, vals):
        res = super().write(vals)
        if any(field in vals for field in self._prep_table_refresh_fields()):
            self.env['pos.prep.order']._notify_pdis(self.ids)
            self.env['pos.prep.display']._send_orders_to_customer_display()
        return res
