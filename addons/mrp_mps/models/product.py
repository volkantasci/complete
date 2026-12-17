# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class MpsProductTemplate(models.Model):
    _inherit = 'product.template'

    schedule_count = fields.Integer(
        string='Schedules',
        compute='_compute_schedule_count',
        help='Number of Master Production Schedule entries for this product.',
    )

    @api.depends('product_variant_ids')
    def _compute_schedule_count(self):
        variant_ids = self.product_variant_ids.ids
        grouped = self.env['mrp.production.schedule']._read_group(
            [('product_id', 'in', variant_ids)],
            ['product_id'],
            ['__count'],
        )
        counts = {product.id: count for product, count in grouped}
        for template in self:
            template.schedule_count = sum(
                counts.get(variant.id, 0)
                for variant in template.product_variant_ids
            )

    def action_open_mps_view(self):
        self.ensure_one()
        action = self.env['ir.actions.actions']._for_xml_id('mrp_mps.action_mrp_mps')
        variant_ids = self.product_variant_ids.ids
        first_variant = variant_ids[0] if variant_ids else False
        action['context'] = {'search_default_product_id': first_variant}
        return action


class MpsProductProduct(models.Model):
    _inherit = 'product.product'

    schedule_count = fields.Integer(
        string='Schedules',
        compute='_compute_schedule_count',
    )

    @api.depends('product_tmpl_id')
    def _compute_schedule_count(self):
        grouped = self.env['mrp.production.schedule']._read_group(
            [('product_id', 'in', self.ids)],
            ['product_id'],
            ['__count'],
        )
        counts = {product.id: count for product, count in grouped}
        for product in self:
            product.schedule_count = counts.get(product.id, 0)

    def action_open_mps_view(self):
        self.ensure_one()
        action = self.env['ir.actions.actions']._for_xml_id('mrp_mps.action_mrp_mps')
        action['context'] = {'search_default_product_id': self.id}
        return action