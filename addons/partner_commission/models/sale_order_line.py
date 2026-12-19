# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    def _get_additional_domain_for_purchase_order_line(self):
        if self.order_id.referrer_id:
            return []
        parent = super()
        if hasattr(parent, "_get_additional_domain_for_purchase_order_line"):
            return parent._get_additional_domain_for_purchase_order_line()
        return [("sale_order_id", "=", self.order_id.id)]
