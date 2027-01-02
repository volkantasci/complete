# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class PaymentTransaction(models.Model):
    _inherit = "payment.transaction"

    def _post_process(self):
        res = super()._post_process()
        done = self.filtered(lambda tx: tx.state == "done" and tx.invoice_ids)
        if done:
            events = (
                self.env["calendar.event"]
                .sudo()
                .with_context(active_test=False)
                .search([("appointment_invoice_id", "in", done.invoice_ids.ids)])
            )
            events._appointment_confirm_on_payment()
        return res
