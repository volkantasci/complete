# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestSaleSubscriptionFlow(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create({"name": "Orbit Logistics"})
        cls.partner_alt = cls.env["res.partner"].create({"name": "Meridian Corp"})
        cls.plan_monthly = cls.env["sale.subscription.plan"].create(
            {
                "name": "QA Monthly",
                "billing_period_value": 1,
                "billing_period_unit": "month",
                "auto_close_limit": 15,
            }
        )
        cls.plan_yearly = cls.env["sale.subscription.plan"].create(
            {
                "name": "QA Yearly",
                "billing_period_value": 1,
                "billing_period_unit": "year",
            }
        )
        cls.product = cls.env["product.product"].create(
            {
                "name": "Managed Cloud Node",
                "type": "service",
                "recurring_invoice": True,
                "list_price": 120.0,
            }
        )
        cls.close_reason = cls.env["sale.order.close.reason"].create({"name": "Budget realignment"})

    def _create_sub(self, plan=None, qty=2.0, price=120.0):
        plan = plan or self.plan_monthly
        return self.env["sale.order"].create(
            {
                "partner_id": self.partner.id,
                "plan_id": plan.id,
                "is_subscription": True,
                "order_line": [
                    Command.create(
                        {
                            "product_id": self.product.id,
                            "product_uom_qty": qty,
                            "price_unit": price,
                            "recurring_invoice": True,
                        }
                    )
                ],
            }
        )

    def test_a1_lifecycle_invoice_prerequisite_mrr_logging(self):
        sub = self._create_sub(self.plan_monthly, qty=2.0, price=120.0)
        self.assertEqual(sub.subscription_state, "1_draft")
        sub.action_confirm()
        self.assertEqual(sub.subscription_state, "3_progress")
        self.assertAlmostEqual(sub.recurring_total, 240.0, places=2)
        self.assertAlmostEqual(sub.recurring_monthly, 240.0, places=2)
        creation_logs = sub.order_log_ids.filtered(lambda rec: rec.event_type == "0_creation")
        self.assertEqual(len(creation_logs), 1)
        self.assertAlmostEqual(creation_logs.amount_signed, 240.0, places=2)

        # R1: Upsell, Renew, and Close blocked before any posted invoice
        with self.assertRaises(ValidationError):
            sub.prepare_upsell_order()
        with self.assertRaises(ValidationError):
            sub.prepare_renewal_order()
        with self.assertRaises(ValidationError):
            sub.set_close(close_reason_id=self.close_reason.id)

        # Cannot cancel active subscription directly
        with self.assertRaises(UserError):
            sub.action_cancel()

        # Post invoice via recurring invoicing
        invoices = sub._create_recurring_invoice(automatic=True)
        self.assertEqual(len(invoices), 1)
        self.assertEqual(invoices.state, "posted")

        # Upsell mid-cycle creates 7_upsell quotation with prorated discount line
        today = fields.Date.context_today(sub)
        sub.write(
            {
                "last_invoice_date": today - timedelta(days=15),
                "next_invoice_date": today + timedelta(days=15),
            }
        )
        upsell_act = sub.prepare_upsell_order()
        upsell = self.env["sale.order"].browse(upsell_act["res_id"])
        self.assertEqual(upsell.subscription_state, "7_upsell")
        self.assertEqual(upsell.subscription_id, sub)
        self.assertTrue(
            upsell.order_line.filtered(lambda ln: ln.display_type == "subscription_discount")
        )
        self.assertEqual(sub.upsell_count, 1)

        # Confirming upsell expands parent MRR and logs 1_expansion
        upsell.action_confirm()
        self.assertAlmostEqual(sub.recurring_monthly, 360.0, places=2)
        self.assertTrue(sub.order_log_ids.filtered(lambda rec: rec.event_type == "1_expansion"))

        # Pause & Resume
        sub.pause_subscription()
        self.assertEqual(sub.subscription_state, "4_paused")
        sub.resume_subscription()
        self.assertEqual(sub.subscription_state, "3_progress")

        # Close via Close Reason Wizard
        wiz = self.env["sale.subscription.close.reason.wizard"].create(
            {
                "order_id": sub.id,
                "close_reason_id": self.close_reason.id,
                "close_date": fields.Date.context_today(sub),
            }
        )
        wiz.set_close()
        self.assertEqual(sub.subscription_state, "6_churn")
        churn_logs = sub.order_log_ids.filtered(lambda rec: rec.event_type == "2_churn")
        self.assertEqual(len(churn_logs), 1)
        self.assertAlmostEqual(churn_logs.amount_signed, -360.0, places=2)

        # Reopen restores 3_progress
        sub.reopen_order()
        self.assertEqual(sub.subscription_state, "3_progress")

    def test_yearly_mrr_normalization_renewal_and_reports(self):
        sub = self._create_sub(self.plan_yearly, qty=1.0, price=1200.0)
        sub.action_confirm()
        self.assertAlmostEqual(sub.recurring_total, 1200.0, places=2)
        self.assertAlmostEqual(sub.recurring_monthly, 100.0, places=2)

        # Post invoice & trigger renewal
        sub._create_recurring_invoice(automatic=True)
        ren_act = sub.prepare_renewal_order()
        renewal = self.env["sale.order"].browse(ren_act["res_id"])
        self.assertEqual(renewal.subscription_state, "2_renewal")
        renewal.order_line.write({"price_unit": 1800.0})
        renewal.action_confirm()
        self.assertEqual(sub.subscription_state, "5_renewed")
        self.assertEqual(renewal.subscription_state, "3_progress")
        self.assertAlmostEqual(renewal.recurring_monthly, 150.0, places=2)
        self.assertTrue(renewal.history_count >= 2)

        # Change Customer Wizard
        cwiz = self.env["sale.subscription.change.customer.wizard"].create(
            {
                "order_id": renewal.id,
                "partner_id": self.partner_alt.id,
                "partner_invoice_id": self.partner_alt.id,
                "partner_shipping_id": self.partner_alt.id,
            }
        )
        cwiz.close()
        self.assertEqual(renewal.partner_id, self.partner_alt)

        # Protected close reason deletion guard
        protected = self.env.ref("sale_subscription.close_reason_auto_close")
        with self.assertRaises(UserError):
            protected.unlink()

        # SQL reports query cleanly
        self.assertTrue(
            self.env["sale.order.log.report"].search_count(
                [("order_id", "in", [sub.id, renewal.id])]
            )
        )
        self.assertTrue(
            self.env["sale.subscription.report"].search_count([("is_subscription", "=", True)])
        )

    def test_04_manual_next_period_invoice_button(self):
        """F1: Create Invoice button generates next recurring invoice after initial billing."""
        sub = self._create_sub(qty=2.0)
        sub.action_confirm()
        first_inv = sub._create_invoices()
        first_inv.action_post()
        self.assertEqual(sub.invoice_status, "invoiced")
        prev_next_date = sub.next_invoice_date

        action = sub.action_create_subscription_invoice()
        self.assertEqual(action["res_model"], "account.move")
        next_inv = self.env["account.move"].browse(action["res_id"])
        self.assertTrue(next_inv.exists())
        self.assertGreater(sub.next_invoice_date, prev_next_date)
