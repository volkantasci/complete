# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


class ProductAttribute(models.Model):
    _inherit = 'product.attribute'

    @api.model
    def _load_pos_preparation_data_fields(self):  # pdis
        return ['id', 'name', 'display_type', 'create_variant']

    @api.model
    def _load_pos_preparation_data_domain(self, data):  # pdis
        values = data.get('product.template.attribute.value')
        if not values:
            return []
        return [('id', 'in', values.attribute_id.ids)]


class ProductTemplateAttributeValue(models.Model):
    _inherit = 'product.template.attribute.value'  # pdis

    @api.model
    def _load_pos_preparation_data_fields(self):  # pdis
        return [
            'id', 'attribute_id', 'name', 'price_extra', 'is_custom',
            'attribute_line_id', 'product_attribute_value_id', 'html_color',
        ]

    @api.model
    def _load_pos_preparation_data_domain(self, data):  # pdis
        lines = data.get('pos.prep.line')
        values = data.get('product.attribute.custom.value')
        value_ids = []
        if lines:
            value_ids += lines.attribute_value_ids.ids
        if values:
            value_ids += values.custom_product_template_attribute_value_id.ids
        return [('id', 'in', sorted(set(value_ids)))]


class ProductAttributeCustomValue(models.Model):
    _inherit = 'product.attribute.custom.value'

    @api.model
    def _load_pos_preparation_data_fields(self):  # pdis
        return [
            'id', 'custom_value', 'custom_product_template_attribute_value_id',
            'pos_order_line_id', 'uuid',
        ]

    @api.model
    def _load_pos_preparation_data_domain(self, data):  # pdis
        lines = data.get('pos.order.line')
        order_lines = data.get('pos.order') or self.env['pos.order']
        if order_lines:
            lines = lines | order_lines.lines
        if not lines:
            return []
        return [('pos_order_line_id', 'in', lines.ids)]
