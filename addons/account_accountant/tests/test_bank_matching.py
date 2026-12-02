# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestBankMatching(TransactionCase):
    def setUp(self):
        super().setUp()
        self.company = self.env.company
        self.bank_journal = self.env["account.journal"].search(
            [("type", "=", "bank"), ("company_id", "=", self.company.id)], limit=1
        )
        self.purchase_journal = self.env["account.journal"].search(
            [("type", "=", "purchase"), ("company_id", "=", self.company.id)], limit=1
        )
        self.expense_acc = self.env["account.account"].search(
            [("account_type", "=", "expense"), ("company_ids", "in", [self.company.id])], limit=1
        )
        self.vendor = self.env["res.partner"].create({"name": "Test Mill Vendor"})

    def test_a5_bill_match_undo_review_and_reconcile_model(self):
        today = fields.Date.context_today(self)
        bill = self.env["account.move"].create(
            {
                "move_type": "in_invoice",
                "journal_id": self.purchase_journal.id,
                "partner_id": self.vendor.id,
                "invoice_date": today,
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": "Machined Steel Plate",
                            "account_id": self.expense_acc.id,
                            "quantity": 1,
                            "price_unit": 450.0,
                        }
                    )
                ],
            }
        )
        bill.action_post()
        payable_line = bill.line_ids.filtered(
            lambda ml: ml.account_id.account_type == "liability_payable"
        )[:1]
        self.assertTrue(payable_line)

        st_line = self.env["account.bank.statement.line"].create(
            {
                "journal_id": self.bank_journal.id,
                "date": today,
                "partner_id": self.vendor.id,
                "payment_ref": "Payment Test Mill Vendor",
                "amount": -450.0,
            }
        )
        self.assertFalse(st_line.is_reconciled)

        # Dialog helper surfaces open payable line
        dlg = self.env["account.bank.statement.line"].get_open_items_for_dialog(
            st_line.id, partner_id=self.vendor.id
        )
        self.assertIn(payable_line.id, [it["id"] for it in dlg["items"]])

        # Match open vendor bill -> bill paid, suspense zero, is_reconciled True
        st_line.set_line_bank_statement_line(payable_line.ids)
        bill.invalidate_recordset(["payment_state", "amount_residual"])
        self.assertTrue(st_line.is_reconciled)
        self.assertTrue(self.company.currency_id.is_zero(bill.amount_residual))
        self.assertIn(bill.payment_state, ("paid", "in_payment"))

        # Batch card metadata reflects reconciled counterpart
        cards = self.env["account.bank.statement.line"].get_bank_rec_card_data(st_line.ids)
        self.assertTrue(cards[st_line.id]["is_reconciled"])
        self.assertEqual(len(cards[st_line.id]["counterpart_lines"]), 1)

        # Bookkeeper flags entry To Review -> dashboard number_to_check increments -> review clears
        st_line.move_id.write({"review_state": "todo"})
        dash = self.bank_journal._get_journal_dashboard_data_batched()[self.bank_journal.id]
        self.assertGreaterEqual(dash["number_to_check"], 1)
        st_line.move_id.set_moves_checked()
        self.assertEqual(st_line.move_id.review_state, "reviewed")

        # Undo reconciliation -> bill unpaid again, suspense line restored
        st_line.action_undo_reconciliation()
        bill.invalidate_recordset(["payment_state", "amount_residual"])
        self.assertFalse(st_line.is_reconciled)
        self.assertAlmostEqual(bill.amount_residual, 450.0, places=2)

        # Automated reconcile model matches label pattern and reconciles to expense account
        rec_model = self.env["account.reconcile.model"].create(
            {
                "name": "Wire Fee Auto Rule",
                "rule_type": "reco_model",
                "trigger": "auto_reconcile",
                "match_label": "contains",
                "match_label_param": "MONTHLY BANK FEE",
                "line_ids": [
                    Command.create(
                        {
                            "account_id": self.expense_acc.id,
                            "amount_type": "percentage",
                            "amount_string": "100",
                            "label": "Bank Fee",
                        }
                    )
                ],
            }
        )
        fee_line = self.env["account.bank.statement.line"].create(
            {
                "journal_id": self.bank_journal.id,
                "date": today,
                "payment_ref": "MONTHLY BANK FEE #42",
                "amount": -25.0,
            }
        )
        matched_cnt = fee_line._try_auto_reconcile_statement_lines()
        self.assertEqual(matched_cnt, 1)
        self.assertTrue(fee_line.is_reconciled)
        self.assertGreaterEqual(rec_model.use_count, 1)

        # Non-bookkeeper cannot mark moves checked
        basic_user = self.env["res.users"].create(
            {
                "name": "Basic Billing User",
                "login": "basic_bankrec_test_user",
                "email": "basic_bankrec_test_user@example.com",
                "group_ids": [Command.set([self.env.ref("account.group_account_basic").id])],
            }
        )
        fee_line.move_id.write({"review_state": "todo"})
        with self.assertRaises(AccessError):
            fee_line.move_id.with_user(basic_user).set_moves_checked()

        # Hashed entry blocks undo
        fee_line.move_id.sudo().write({"inalterable_hash": "deadbeefhash0001"})
        with self.assertRaises(UserError):
            fee_line.action_undo_reconciliation()
