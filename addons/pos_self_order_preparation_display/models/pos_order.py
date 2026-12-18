# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


class PosOrder(models.Model):  # pos-sopd
    _inherit = 'pos.order'

    @api.model
    def _load_pos_preparation_data_fields(self):
        parent = super()
        if hasattr(parent, '_load_pos_preparation_data_fields'):
            base = parent._load_pos_preparation_data_fields()
        else:
            base = []
        return list(base) + ['table_stand_number']

    def can_be_cancelled(self):
        self.ensure_one()
        lines = self.prep_order_ids.prep_line_ids
        if not lines:
            return True
        routed = lines.filtered(lambda line: line.prep_display_ids)
        return not routed
