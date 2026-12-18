# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


class PosConfig(models.Model):  # pos-sopd
    _inherit = 'pos.config'

    @api.model
    def _load_pos_preparation_data_fields(self):
        parent = super()
        if hasattr(parent, '_load_pos_preparation_data_fields'):
            base = parent._load_pos_preparation_data_fields()
        else:
            base = []
        return list(base) + ['name', 'has_paper']
