# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class SaleOrderLineWebsiteSubscription(models.Model):
    _inherit = "sale.order.line"

    def _is_reorder_allowed(self):
        self.ensure_one()
        if self.recurring_invoice:
            return False
        return super()._is_reorder_allowed()

    def _get_pricelist_price(self):
        self.ensure_one()
        if self.product_id and self.product_id.product_tmpl_id._is_donation() and self.price_unit:
            return self.price_unit
        return super()._get_pricelist_price()
