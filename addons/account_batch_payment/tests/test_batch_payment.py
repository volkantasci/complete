# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestAccountBatchPayment(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.eur = cls.env.ref("base.EUR")
        cls.eur.active = True
        cls.partner = cls.env["res.partner"].create({"name": "Batch Test Client"})
        cls.bank_journal = cls.env["account.journal"].create(
            {
                "name": "Batch Test Bank",
                "type": "bank",
                "code": "BTBK",
                "company_id": cls.company.id,
            }
        )
        cls.manual_line = cls.bank_journal.inbound_payment_method_line_ids.filtered(
            lambda line: line.code == "manual"
        )[:1]

    def _make_payment(self, amount=100.0, post=True):
        pay = self.env["account.payment"].create(
            {
                "payment_type": "inbound",
                "partner_type": "customer",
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

    def test_01_batch_lifecycle_and_constraints(self):
        p1 = self._make_payment(250.0)
        p2 = self._make_payment(150.0)
        action = (p1 | p2).create_batch_payment()
        batch = self.env["account.batch.payment"].browse(action["res_id"])
        self.assertEqual(batch.state, "draft")
        self.assertAlmostEqual(batch.amount_unsigned, 400.0, places=2)
        self.assertTrue(batch.name.startswith("BATCH/IN/"))

        # Prevent double-batching
        with self.assertRaises(ValidationError):
            self.env["account.batch.payment"].create(
                {
                    "journal_id": self.bank_journal.id,
                    "batch_type": "inbound",
                    "payment_method_id": self.manual_line.payment_method_id.id,
                    "payment_ids": [(4, p1.id)],
                }
            )

        # Validate batch transitions to sent
        batch.validate_batch()
        self.assertEqual(batch.state, "sent")
        self.assertTrue(p1.is_sent and p2.is_sent)

        # Block deletion when export_file is stored and payments are sent
        batch.export_file = batch._encode_bytes(b"<sample/>")
        with self.assertRaises(UserError):
            batch.unlink()

        # Matching all payments on a bank statement moves batch to reconciled
        (p1 | p2).write({"is_matched": True})
        batch.invalidate_recordset(["state"])
        self.assertEqual(batch.state, "reconciled")

    def test_02_batch_summary_pdf_and_draft_guard(self):
        draft_pay = self._make_payment(50.0, post=False)
        with self.assertRaises(UserError):
            draft_pay.create_batch_payment()

        p_ok = self._make_payment(90.0)
        res = p_ok.create_batch_payment()
        batch = self.env["account.batch.payment"].browse(res["res_id"])
        report_action = batch.print_batch_payment()
        self.assertEqual(report_action["type"], "ir.actions.report")
        self.assertTrue(
            report_action.get("report_name") == "account_batch_payment.print_batch_payment_template"
            or report_action.get("id")
            == self.env.ref("account_batch_payment.action_print_batch_payment").id
        )

    def test_03_invoice_reconciled_unmatched_payment_can_be_batched(self):
        """Odoo 20 marks invoice-reconciled payments state='reconciled' while is_matched=False."""
        sale_j = self.env["account.journal"].search(
            [("type", "=", "sale"), ("company_id", "=", self.company.id)], limit=1
        )
        inv = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "company_id": self.company.id,
                "journal_id": sale_j.id,
                "partner_id": self.partner.id,
                "invoice_line_ids": [
                    (0, 0, {"name": "Service", "quantity": 1.0, "price_unit": 120.0})
                ],
            }
        )
        inv.action_post()
        pay = self._make_payment(120.0)
        lines = (inv.line_ids | pay.move_id.line_ids).filtered(
            lambda ln: ln.account_id.account_type == "asset_receivable" and not ln.reconciled
        )
        lines.reconcile()
        self.assertFalse(pay.is_matched)
        action = pay.create_batch_payment()
        batch = self.env["account.batch.payment"].browse(action["res_id"])
        batch.validate_batch()
        self.assertEqual(batch.state, "sent")
        liquidity, _counterpart, _writeoff = pay._seek_for_lines()
        st_line = self.env["account.bank.statement.line"].create(
            {
                "journal_id": self.bank_journal.id,
                "amount": 120.0,
                "payment_ref": pay.name,
                "partner_id": self.partner.id,
            }
        )
        suspense = st_line.move_id.line_ids.filtered(
            lambda ln: ln.account_id != self.bank_journal.default_account_id
        )
        st_line.move_id.button_draft()
        suspense.write({"account_id": liquidity.account_id.id})
        st_line.move_id.action_post()
        (liquidity | suspense).reconcile()
        self.assertTrue(pay.is_matched)
        self.assertEqual(batch.state, "reconciled")

        cfg = self.env["res.config.settings"].create({})
        self.assertTrue(cfg.module_account_batch_payment)
