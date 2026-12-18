# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


class PosPreset(models.Model):
    _inherit = 'pos.preset'

    @api.model
    def _load_pos_preparation_data_fields(self):  # pdis
        return [
            'id', 'name', 'color', 'use_timing', 'slots_per_interval',
            'interval_time', 'attendance_ids', 'resource_calendar_id',
            'identification', 'is_return',
        ]

    @api.model
    def _load_pos_preparation_data_domain(self, data):  # pdis
        configs = data.get('pos.config')
        if not configs:
            return []
        preset_ids = configs.available_preset_ids.ids + configs.default_preset_id.ids
        return [('id', 'in', preset_ids)]
