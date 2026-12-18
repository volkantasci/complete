# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


class PosPrepLine(models.Model):  # pos-otd
    _inherit = 'pos.prep.line'  # pdis-bridge

    @api.model
    def change_state_status(self, line_updates):  # pdis-bridge
        res = super().change_state_status(line_updates)  # pdis-bridge
        self.env['pos.prep.display']._send_orders_to_customer_display()  # pdis-bridge
        return res

    @api.model
    def change_prep_line_stage(self, line_ids, direction=1, display_id=None):  # pdis-bridge
        res = super().change_prep_line_stage(line_ids, direction=direction, display_id=display_id)
        self.env['pos.prep.display']._send_orders_to_customer_display()  # pdis-bridge
        return res
