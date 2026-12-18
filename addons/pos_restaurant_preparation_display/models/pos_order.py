# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models  # pdis-bridge


class PosOrder(models.Model):  # pos-rpd
    _inherit = 'pos.order'

    @api.model
    def _load_pos_preparation_data_fields(self):  # pdis-bridge
        parent = super()
        if hasattr(parent, '_load_pos_preparation_data_fields'):  # pdis-bridge
            base = parent._load_pos_preparation_data_fields()  # pdis-bridge
        else:
            base = []
        return list(base) + ['table_id', 'customer_count']  # pdis-bridge

    def _prep_table_refresh_fields(self):  # pdis-bridge
        return ('table_id', 'floating_order_name')  # pos-rpd

    def write(self, vals):
        res = super().write(vals)
        if any(field in vals for field in self._prep_table_refresh_fields()):  # pdis-bridge
            self.env['pos.prep.order']._notify_pdis(self.ids)  # pdis-bridge
            self.env['pos.prep.display']._send_orders_to_customer_display()  # pdis-bridge
        return res
