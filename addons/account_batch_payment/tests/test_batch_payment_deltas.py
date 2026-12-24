# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command, fields
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestBatchPaymentDeltas(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.partner = cls.env["res.partner"].create({"name": "Batch Delta Client"})
        cls.bank_journal = cls.env["account.journal"].create(
            {
                "name": "Batch Delta Bank",
                "type": "bank",
                "code": "BTDL",
                "company_id": cls.company.id,
            }
        )
        cls.manual_line = cls.bank_journal.inbound_payment_method_line_ids.filtered(
            lambda line: line.code == "manual"
        )[:1]

    def _make_payment(self, amount=100.0, post=True, payment_type="inbound"):
        pay = self.env["account.payment"].create(
            {
                "payment_type": payment_type,
                "partner_type": "customer" if payment_type == "inbound" else "supplier",
                "partner_id": self.partner.id,
                "amount": amount,
                "journal_id": self.bank_journal.id,
                "payment_method_line_id": self.manual_line.id,
                "company_id": self.company.id,
            }
        )
        if post:
            pay.action_post()
        return pay

    def test_d41_batch_type_from_method_and_mixed_payment_types(self):
        p1 = self._make_payment(100.0)
        p2 = self._make_payment(50.0)
        action = (p1 | p2).create_batch_payment()
        batch = self.env["account.batch.payment"].browse(action["res_id"])
        self.assertEqual(batch.batch_type, p1.payment_method_id.payment_type)
        # Mixing inbound and outbound payments under one method/journal is accepted
        p3 = self._make_payment(30.0)
        out_pay = self._make_payment(30.0, payment_type="outbound")
        batch2 = self.env["account.batch.payment"].create(
            {
                "journal_id": self.bank_journal.id,
                "batch_type": batch.batch_type,
                "payment_method_id": p3.payment_method_id.id,
                "payment_ids": [Command.set((p3 | out_pay).ids)],
            }
        )
        self.assertTrue(batch2.exists())

    def test_d41_reject_batch_type_not_in_payment_types(self):
        p1 = self._make_payment(100.0)
        method = self.env["account.payment.method"].search(
            [("code", "=", p1.payment_method_code), ("payment_type", "=", "inbound")],
            limit=1,
        )
        wrong_type = "outbound" if method.payment_type == "inbound" else "inbound"
        with self.assertRaises(ValidationError):
            self.env["account.batch.payment"].create(
                {
                    "journal_id": self.bank_journal.id,
                    "batch_type": wrong_type,
                    "payment_method_id": p1.payment_method_id.id,
                    "payment_ids": [Command.set(p1.ids)],
                }
            )

    def test_d42_hashed_invoice_stays_posted_on_unreconciliation(self):
        inv = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "journal_id": self.env["account.journal"]
                .search([("type", "=", "sale"), ("company_id", "=", self.company.id)], limit=1)
                .id,
                "partner_id": self.partner.id,
                "invoice_date": fields.Date.context_today(self),
                "invoice_line_ids": [
                    Command.create({"name": "Hashed", "quantity": 1.0, "price_unit": 100.0})
                ],
            }
        )
        inv.action_post()
        pay = self._make_payment(100.0)
        pay.action_post()
        invoice_lines = inv.line_ids.filtered(
            lambda aml: aml.account_id.account_type == "asset_receivable"
        )
        pay_lines = pay.move_id.line_ids.filtered(
            lambda aml: aml.account_id.account_type == "asset_receivable"
        )
        (invoice_lines | pay_lines).reconcile()
        batch = self.env["account.batch.payment"].browse(
            pay.create_batch_payment()["res_id"]
        )
        batch.validate_batch()
        inv.sudo().write({"inalterable_hash": "hash-keep-001"})
        st_line = self.env["account.bank.statement.line"].create(
            {
                "journal_id": self.bank_journal.id,
                "payment_ref": pay.name,
                "amount": 100.0,
                "partner_id": self.partner.id,
            }
        )
        # Reconcile the statement line's suspense line with the payment's liquidity line
        liquidity, _counterpart, _writeoff = pay._seek_for_lines()
        st_line.move_id.button_draft()
        suspense = st_line.move_id.line_ids.filtered(
            lambda aml: aml.account_id != self.bank_journal.default_account_id
        )
        suspense.write({"account_id": liquidity.account_id.id})
        st_line.move_id.action_post()
        (liquidity | suspense).reconcile()
        st_line.invalidate_recordset(["is_reconciled"])
        self.assertTrue(st_line.is_reconciled)
        self.assertTrue(pay.is_matched)
        self.assertEqual(batch.state, "reconciled")
        batch_count_before = len(batch.payment_ids)
        # Unreconciling the statement line must not fail on the hashed invoice
        st_line.action_undo_reconciliation()
        self.assertTrue(inv.inalterable_hash)
        self.assertEqual(inv.state, "posted")
        self.assertEqual(len(batch.payment_ids), batch_count_before)
        self.assertIn(pay, batch.payment_ids)
        self.assertIn(pay.state, ("paid", "reconciled"))
        self.assertEqual(pay.move_id.state, "posted")
        self.assertFalse(st_line.is_reconciled)

    def test_d44_batch_list_columns_and_report(self):
        view = self.env.ref("account_batch_payment.view_batch_payment_list")
        arch = view.arch
        self.assertIn('name="amount"', arch)
        self.assertIn('optional="hide"', arch)
        self.assertIn("amount_residual_currency", arch)

    def test_d44_preferred_batch_ordering(self):
        p1 = self._make_payment(10.0)
        b1 = self.env["account.batch.payment"].browse(p1.create_batch_payment()["res_id"])
        p2 = self._make_payment(20.0)
        b2 = self.env["account.batch.payment"].browse(p2.create_batch_payment()["res_id"])
        ordered = self.env["account.batch.payment"].with_context(
            preferred_batch_ids=[b1.id]
        ).search([("id", "in", (b1 | b2).ids)])
        self.assertEqual(ordered[0], b1)

    def test_d43_error_wizard_valid_states(self):
        p_ok = self._make_payment(50.0)
        p_cancel = self._make_payment(70.0)
        p_cancel.action_cancel()
        action = (p_ok | p_cancel).with_context(
            open_create_batch_error_wizard=True
        ).create_batch_payment()
        self.assertEqual(action["res_model"], "account.create.batch.error.wizard")
        wiz = self.env["account.create.batch.error.wizard"].browse(action["res_id"])
        result = wiz.action_create_batch()
        self.assertEqual(result.get("res_model"), "account.batch.payment")
        batch = self.env["account.batch.payment"].browse(result.get("res_id"))
        self.assertIn(p_ok, batch.payment_ids)
        self.assertNotIn(p_cancel, batch.payment_ids)
