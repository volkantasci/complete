# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models  # mps-clean


class MpsProductTemplate(models.Model):  # mps-clean
    _inherit = 'product.template'  # mps-clean

    schedule_count = fields.Integer(  # mps-clean
        string='Schedules',
        compute='_compute_schedule_count',  # mps-clean
        help='Number of Master Production Schedule entries for this product.',  # mps-clean
    )

    @api.depends('product_variant_ids')
    def _compute_schedule_count(self):  # mps-clean
        variant_ids = self.product_variant_ids.ids  # mps-clean
        grouped = self.env['mrp.production.schedule']._read_group(  # mps-clean
            [('product_id', 'in', variant_ids)],  # mps-clean
            ['product_id'],
            ['__count'],
        )
        counts = {product.id: count for product, count in grouped}  # mps-clean
        for template in self:
            template.schedule_count = sum(  # mps-clean
                counts.get(variant.id, 0)
                for variant in template.product_variant_ids  # mps-clean
            )

    def action_open_mps_view(self):  # mps-clean
        self.ensure_one()
        action = self.env['ir.actions.actions']._for_xml_id('mrp_mps.action_mrp_mps')  # mps-clean
        variant_ids = self.product_variant_ids.ids  # mps-clean
        first_variant = variant_ids[0] if variant_ids else False  # mps-clean
        action['context'] = {'search_default_product_id': first_variant}  # mps-clean
        return action


class MpsProductProduct(models.Model):  # mps-clean
    _inherit = 'product.product'  # mps-clean

    schedule_count = fields.Integer(  # mps-clean
        string='Schedules',
        compute='_compute_schedule_count',  # mps-clean
    )

    @api.depends('product_tmpl_id')
    def _compute_schedule_count(self):  # mps-clean
        grouped = self.env['mrp.production.schedule']._read_group(  # mps-clean
            [('product_id', 'in', self.ids)],  # mps-clean
            ['product_id'],
            ['__count'],
        )
        counts = {product.id: count for product, count in grouped}  # mps-clean
        for product in self:
            product.schedule_count = counts.get(product.id, 0)  # mps-clean

    def action_open_mps_view(self):  # mps-clean
        self.ensure_one()
        action = self.env['ir.actions.actions']._for_xml_id('mrp_mps.action_mrp_mps')  # mps-clean
        action['context'] = {'search_default_product_id': self.id}  # mps-clean
        return action
