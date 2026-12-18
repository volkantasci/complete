# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


class PosConfig(models.Model):
    _inherit = 'pos.config'

    @api.model
    def _load_pos_preparation_data_fields(self):  # pdis
        parent = super()
        base = (
            parent._load_pos_preparation_data_fields()
            if hasattr(parent, '_load_pos_preparation_data_fields')
            else []
        )
        return list(base) + [
            'id', 'name', 'preparation_printer_ids', 'module_pos_restaurant', 'use_presets',
        ]

    @api.model
    def _load_pos_preparation_data_domain(self, data):  # pdis
        parent = super()
        if hasattr(parent, '_load_pos_preparation_data_domain'):
            return parent._load_pos_preparation_data_domain(data)
        return []
