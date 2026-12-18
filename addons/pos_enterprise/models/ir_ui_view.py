# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


class IrUiView(models.Model):
    _inherit = 'ir.ui.view'

    @api.model
    def _load_pos_preparation_data_fields(self):  # pdis
        return ['id', 'key']

    @api.model
    def _load_pos_preparation_data_domain(self, data):  # pdis
        return [('key', 'in', ['point_of_sale.pos_order_change_receipt'])]

    @api.model
    def _load_pos_preparation_data_read(self, records, config=None):
        read_records = super()._load_pos_preparation_data_read(records, config)
        for key in ['point_of_sale.pos_order_change_receipt']:
            view = self.env.ref(key, raise_if_not_found=False)
            if view:
                read_records.append({
                    'id': view.id,
                    'key': key,
                    '_template': self.env['ir.qweb']._get_template(key)[1],
                })
        return read_records
