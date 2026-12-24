# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.addons.payment import utils as payment_utils
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestSepaTokenDeltas(TransactionCase):
    def test_d47_access_token_bound_to_transaction_id(self):
        provider = self.env["payment.provider"].search(
            [("custom_mode", "=", "sepa_direct_debit")], limit=1
        )
        if not provider:
            self.skipTest("SEPA direct debit provider unavailable")
        method = provider.payment_method_ids.filtered(
            lambda m: m.code == "sepa_direct_debit"
        )[:1] or provider.payment_method_ids[:1]
        tx = self.env["payment.transaction"].create(
            {
                "provider_id": provider.id,
                "payment_method_id": method.id,
                "reference": "TX-TOKEN-REF",
                "amount": 25.0,
                "currency_id": self.env.company.currency_id.id,
                "partner_id": self.env.user.partner_id.id,
                "operation": "online_direct",
            }
        )
        values = tx._get_specific_processing_values({})
        token_str = values["access_token"]
        expected = payment_utils.generate_access_token(tx.id, env=self.env)
        self.assertEqual(token_str, expected)
        ref_token = payment_utils.generate_access_token(tx.reference, env=self.env)
        self.assertNotEqual(token_str, ref_token)
