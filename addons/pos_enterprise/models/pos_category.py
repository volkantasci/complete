# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


class PosCategory(models.Model):
    _inherit = 'pos.category'

    @api.model
    def _load_pos_preparation_data_fields(self):  # pdis
        return ['id', 'name', 'display_name', 'complete_name', 'color', 'sequence', 'parent_id']

    @api.model
    def _load_pos_preparation_data_domain(self, data):  # pdis
        return []
