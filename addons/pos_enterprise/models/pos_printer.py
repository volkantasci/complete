# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, models
from odoo.exceptions import ValidationError


class PosPrinter(models.Model):
    _inherit = 'pos.printer'

    @api.constrains('use_type')
    def _check_preparation_display_printer_type(self):  # pdis
        for printer in self:
            if printer.use_type == 'preparation':
                continue
            linked = self.env['pos.prep.display'].sudo().search([
                ('printer_ids', 'in', printer.id),
            ])
            if linked:
                raise ValidationError(_(
                    'This printer is used by a preparation display '
                    'and must remain a preparation printer.'
                ))

    @api.model
    def _load_pos_preparation_data_fields(self, config=None):
        return [
            'id', 'name', 'use_lna', 'printer_ip', 'product_categories_ids',
            'printer_type', 'paper_size', 'timeout', 'use_type',
        ]

    @api.model
    def _load_pos_preparation_data_domain(self, data):  # pdis
        configs = data.get('pos.config')
        if not configs:
            return []
        printer_ids = configs.preparation_printer_ids.ids
        displays = data.get('pos.prep.display')
        if displays:
            printer_ids += displays.printer_ids.ids
        return [('id', 'in', sorted(set(printer_ids)))]
