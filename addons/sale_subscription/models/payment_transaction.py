# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class PaymentTransaction(models.Model):
    _inherit = "payment.transaction"

    def _cancel_subscription_draft_invoices(self):
        """Cancel draft invoices of the subscription orders linked to this transaction (R30)."""
        for tx in self:
            orders = tx.sale_order_ids.filtered(
                lambda order: order.is_subscription and order.state == "sale"
            )
            if not orders:
                continue
            draft_invoices = orders.invoice_ids.filtered(lambda inv: inv.state == "draft")
            if draft_invoices:
                draft_invoices.button_cancel()

    def _invoice_sale_orders(self):
        self._cancel_subscription_draft_invoices()
        return super()._invoice_sale_orders()
