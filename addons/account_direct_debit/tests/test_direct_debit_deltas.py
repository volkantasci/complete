# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields
from odoo.exceptions import RedirectWarning, UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestDirectDebitDeltas(TransactionCase):
    def test_d45_direct_debit_confirmation_requires_customer(self):
        company = self.env.company
        journal = self.env["account.journal"].search(
            [("type", "=", "bank"), ("company_id", "=", company.id)], limit=1
        )
        method_line = journal.inbound_payment_method_line_ids.filtered(
            lambda line: line.code == "manual"
        )[:1]
        payment = self.env["account.payment"].create(
            {
                "payment_type": "inbound",
                "partner_type": "customer",
                "amount": 100.0,
                "journal_id": journal.id,
                "payment_method_line_id": method_line.id,
                "company_id": company.id,
            }
        )
        payment.needs_mandate_of_type = "generic"
        with self.assertRaises(UserError):
            payment._validate_mandate_for_posting()
        # With a customer and no usable mandate -> redirect warning to create one
        partner = self.env["res.partner"].create({"name": "DD Delta Client"})
        payment.partner_id = partner
        payment.needs_mandate_of_type = "generic"
        with self.assertRaises(RedirectWarning):
            payment._validate_mandate_for_posting()
        # With a usable active mandate -> confirmation succeeds
        partner_bank = self.env["res.partner.bank"].create(
            {
                "account_number": "BE68539007547034",
                "partner_id": partner.id,
                "allow_out_payment": True,
            }
        )
        mandate = self.env["account.direct.debit.mandate"].create(
            {
                "partner_id": partner.id,
                "partner_bank_id": partner_bank.id,
                "company_id": company.id,
                "mandate_type": "generic",
                "start_date": fields.Date.context_today(self),
                "state": "active",
            }
        )
        payment.partner_id = partner
        payment.needs_mandate_of_type = "generic"
        payment.mandate_id = mandate
        payment._validate_mandate_for_posting()
        self.assertEqual(payment.mandate_id, mandate)
