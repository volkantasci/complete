# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


class PosOrderLine(models.Model):  # pos-rpd
    _inherit = 'pos.order.line'

    @api.model
    def _load_pos_preparation_data_fields(self):
        parent = super()
        if hasattr(parent, '_load_pos_preparation_data_fields'):
            base = parent._load_pos_preparation_data_fields()
        else:
            base = []
        return list(base) + ['course_id', 'uuid']
