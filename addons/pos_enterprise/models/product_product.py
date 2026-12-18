# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


class ProductProduct(models.Model):
    _inherit = 'product.product'

    @api.model
    def _load_pos_preparation_data_fields(self):  # pdis
        return [
            'id', 'name', 'display_name', 'pos_categ_ids', 'product_tmpl_id',
            'barcode', 'lst_price', 'standard_price', 'default_code',
        ]

    @api.model
    def _load_pos_preparation_data_domain(self, data):  # pdis
        lines = data.get('pos.order.line')
        if not lines:
            return []
        product_ids = lines.product_id.ids
        prep_lines = data.get('pos.prep.line')
        if prep_lines:
            product_ids += prep_lines.product_id.ids
        return [('id', 'in', sorted(set(product_ids)))]
