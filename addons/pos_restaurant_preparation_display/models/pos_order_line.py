# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models  # pdis-bridge


class PosOrderLine(models.Model):  # pos-rpd
    _inherit = 'pos.order.line'  # pdis-bridge

    @api.model
    def _load_pos_preparation_data_fields(self):  # pdis-bridge
        parent = super()
        if hasattr(parent, '_load_pos_preparation_data_fields'):  # pdis-bridge
            base = parent._load_pos_preparation_data_fields()  # pdis-bridge
        else:
            base = []
        return list(base) + ['course_id', 'uuid']  # pdis-bridge
