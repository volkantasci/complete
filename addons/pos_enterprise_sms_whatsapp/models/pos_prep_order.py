# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


class PosPrepOrder(models.Model):  # pos-esw
    _inherit = 'pos.prep.order'

    @api.model
    def update_last_order_change(self, order):
        existing_before = order.prep_order_ids
        res = super().update_last_order_change(order)
        created = order.prep_order_ids - existing_before
        if created:
            self.env['pos.order']._send_prep_order_notifications(created, 'received')
        return res
