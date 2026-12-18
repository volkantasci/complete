# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models  # pdis-bridge


class PosPrepOrder(models.Model):  # pos-esw
    _inherit = 'pos.prep.order'  # pdis-bridge

    @api.model
    def update_last_order_change(self, order):  # pdis-bridge
        existing_before = order.prep_order_ids  # pdis-bridge
        res = super().update_last_order_change(order)  # pdis-bridge
        created = order.prep_order_ids - existing_before  # pdis-bridge
        if created:
            self.env['pos.order']._send_prep_order_notifications(created, 'received')  # pdis-bridge
        return res
