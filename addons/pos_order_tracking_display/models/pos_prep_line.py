# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class PosPrepLine(models.Model):  # pos-otd
    _inherit = 'pos.prep.line'

    def change_state_status(self, line_updates):
        res = super().change_state_status(line_updates)
        self.env['pos.prep.display']._send_orders_to_customer_display()
        return res

    def change_prep_line_stage(self, line_ids, direction=1, display_id=None):
        res = super().change_prep_line_stage(line_ids, direction=direction, display_id=display_id)
        self.env['pos.prep.display']._send_orders_to_customer_display()
        return res

