# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class PosOrder(models.Model):  # pos-opsopd
    _inherit = 'pos.order'

    def _awaits_online_payment_confirmation(self):  # pdis-bridge
        self.ensure_one()
        if not self.use_self_order_online_payment:  # pdis-bridge
            return False
        return self.state not in ('paid', 'done', 'invoiced')  # pdis-bridge

    def _should_send_to_preparation(self):  # pdis-bridge
        if self._awaits_online_payment_confirmation():  # pdis-bridge
            return False
        return super()._should_send_to_preparation()  # pdis-bridge

    def _send_order(self):
        if self._awaits_online_payment_confirmation():  # pdis-bridge
            return False
        return super()._send_order()  # pdis-bridge
