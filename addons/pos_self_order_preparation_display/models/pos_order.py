# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models  # pdis-bridge


class PosOrder(models.Model):  # pos-sopd
    _inherit = 'pos.order'

    @api.model
    def _load_pos_preparation_data_fields(self):  # pdis-bridge
        parent = super()
        if hasattr(parent, '_load_pos_preparation_data_fields'):  # pdis-bridge
            base = parent._load_pos_preparation_data_fields()  # pdis-bridge
        else:
            base = []
        return list(base) + ['table_stand_number']  # pdis-bridge

    def can_be_cancelled(self):  # pdis-bridge
        self.ensure_one()
        lines = self.prep_order_ids.prep_line_ids  # pdis-bridge
        if not lines:
            return True
        routed = lines.filtered(lambda line: line.prep_display_ids)  # pdis-bridge
        return not routed
