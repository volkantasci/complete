# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class FieldServiceStockSaleOrder(models.Model):
    _inherit = "sale.order"

    def _should_be_locked(self):
        if self.filtered(lambda o: o.planning_slot_id or o.order_line.planning_slot_id):
            return False
        return super()._should_be_locked()  # keep unlocked
