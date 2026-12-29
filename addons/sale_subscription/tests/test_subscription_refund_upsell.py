# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date, timedelta

from odoo import Command, fields
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestSubscriptionRefundUpsell(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create(
            {"name": "Refund Upsell Customer", "email": "refund.upsell@example.test"}
        )
        cls.partner2 = cls.env["res.partner"].create({"name": "Second Customer"})
        cls.plan = cls.env["sale.subscription.plan"].create(
            {
                "name": "QA Monthly Refund",
                "billing_period_value": 1,
                "billing_period_unit": "month",
                "auto_close_limit": 15,
            }
        )
        cls.yearly = cls.env["sale.subscription.plan"].create(
            {
                "name": "QA Yearly Recompute",
                "billing_period_value": 1,
                "billing_period_unit": "year",
            }
        )
        cls.product = cls.env["product.product"].create(
            {
                "name": "Managed Cluster Node",
                "type": "service",
                "recurring_invoice": True,
                "list_price": 100.0,
            }
        )
        cls.product2 = cls.env["product.product"].create(
            {
                "name": "One Time Setup",
                "type": "service",
                "recurring_invoice": False,
                "list_price": 50.0,
            }
        )

    def _create_sub(self, partner=None, plan=None):
        return self.env["sale.order"].create(
            {
                "partner_id": (partner or self.partner).id,
                "plan_id": (plan or self.plan).id,
                "is_subscription": True,
                "order_line": [
                    Command.create(
                        {
                            "product_id": self.product.id,
                            "product_uom_qty": 2.0,
                            "price_unit": 100.0,
                            "recurring_invoice": True,
                        }
                    ),
                    Command.create(
                        {
                            "product_id": self.product2.id,
                            "product_uom_qty": 1.0,
                            "price_unit": 50.0,
                            "recurring_invoice": False,
                        }
                    ),
                ],
            }
        )

    def _posted_invoice(self, sub):
        sub.action_confirm()
        inv = sub._create_invoices()
        inv.invoice_date = fields.Date.context_today(sub)
        inv.action_post()
        return inv

    def _refund(self, invoice):
        wiz = (
            self.env["account.move.reversal"]
            .with_context(active_model="account.move", active_ids=invoice.ids)
            .create({"reason": "Refund test", "journal_id": invoice.journal_id.id})
        )
        res = wiz.reverse_moves()
        if res.get("res_id"):
            refund = self.env["account.move"].browse(res["res_id"])
        else:
            refund = wiz.new_move_ids
        return refund

    def test_r29_deferred_dates_only_on_recurring_lines(self):
        sub = self._create_sub()
        inv = self._posted_invoice(sub)
        rec_line = inv.invoice_line_ids.filtered(lambda ln: ln.product_id == self.product)
        one_line = inv.invoice_line_ids.filtered(lambda ln: ln.product_id == self.product2)
        self.assertTrue(rec_line.deferred_start_date)
        self.assertTrue(rec_line.deferred_end_date)
        self.assertFalse(one_line.deferred_start_date)
        self.assertFalse(one_line.deferred_end_date)

    def test_r29_post_advances_and_refund_resets_next_invoice(self):
        sub = self._create_sub()
        sub.action_confirm()
        period_start = date(2026, 1, 1)
        sub.write({"next_invoice_date": period_start})
        inv = sub._create_invoices()
        inv.action_post()
        # posted invoice advances the next invoice date to the day after the period end
        self.assertEqual(sub.next_invoice_date, date(2026, 2, 1))
        refund = self._refund(inv)
        refund.action_post()
        # full refund of the period invoice resets the next invoice date to the period start
        self.assertEqual(sub.next_invoice_date, period_start)
        reset_msg = sub.message_ids.filtered(
            lambda msg: "next invoice date was reset" in (msg.body or "")
        )
        self.assertTrue(reset_msg)

    def test_r29_partial_refund_does_not_reset(self):
        sub = self._create_sub()
        sub.action_confirm()
        sub.write({"next_invoice_date": date(2026, 1, 1)})
        inv = sub._create_invoices()
        inv.action_post()
        self.assertEqual(sub.next_invoice_date, date(2026, 2, 1))
        refund = self._refund(inv)
        # reduce the refund total so it no longer matches the reversed move
        product_line = refund.invoice_line_ids.filtered(lambda ln: ln.product_id == self.product)
        product_line.write({"price_unit": 50.0})
        refund.action_post()
        self.assertEqual(sub.next_invoice_date, date(2026, 2, 1))
        check_msg = sub.message_ids.filtered(
            lambda msg: "next invoice date was not reset" in (msg.body or "")
        )
        self.assertTrue(check_msg)

    def test_r29_upsell_refund_does_not_reset_parent(self):
        sub = self._create_sub()
        sub.action_confirm()
        sub.write({"next_invoice_date": date(2026, 1, 1)})
        inv = sub._create_invoices()
        inv.action_post()
        sub.write(
            {
                "last_invoice_date": date(2026, 1, 1),
                "next_invoice_date": date(2026, 1, 20),
            }
        )
        act = sub.prepare_upsell_order()
        upsell = self.env["sale.order"].browse(act["res_id"])
        upsell.action_confirm()
        sub.next_invoice_date = date(2026, 1, 20)
        upsell_inv = upsell._create_invoices()
        upsell_inv.action_post()
        before = sub.next_invoice_date
        upsell_refund = self._refund(upsell_inv)
        upsell_refund.action_post()
        self.assertEqual(sub.next_invoice_date, before)

    def test_r29_2_draft_resets_next_invoice(self):
        sub = self._create_sub()
        sub.action_confirm()
        sub.write({"next_invoice_date": date(2026, 1, 1)})
        inv = sub._create_invoices()
        inv.action_post()
        self.assertEqual(sub.next_invoice_date, date(2026, 2, 1))
        inv.button_draft()
        self.assertEqual(sub.next_invoice_date, date(2026, 1, 1))

    def test_r29_2_non_resettable_refund_draft_does_not_reset(self):
        sub = self._create_sub()
        sub.action_confirm()
        sub.write({"next_invoice_date": date(2026, 1, 1)})
        inv = sub._create_invoices()
        inv.action_post()
        refund = self._refund(inv)
        product_line = refund.invoice_line_ids.filtered(lambda ln: ln.product_id == self.product)
        product_line.write({"price_unit": 50.0})
        refund.action_post()
        sub.next_invoice_date = date(2026, 2, 1)
        refund.button_draft()
        self.assertEqual(sub.next_invoice_date, date(2026, 2, 1))

    def test_r31_prorated_discount_rounded_to_precision(self):
        sub = self._create_sub()
        sub.action_confirm()
        sub.write({"next_invoice_date": date(2026, 1, 1)})
        inv = sub._create_invoices()
        inv.action_post()
        today = fields.Date.context_today(sub)
        sub.write(
            {
                "last_invoice_date": today - timedelta(days=10),
                "next_invoice_date": today + timedelta(days=20),
            }
        )
        act = sub.prepare_upsell_order()
        upsell = self.env["sale.order"].browse(act["res_id"])
        up_line = upsell.order_line.filtered(lambda ln: ln.product_id == self.product)
        precision = self.env["decimal.precision"].precision_get("Discount")
        self.assertEqual(up_line.discount, round(up_line.discount, precision))
        self.assertGreater(up_line.discount, 0.0)

    def test_r31_sent_upsell_recomputes_on_start_date_change(self):
        sub = self._create_sub()
        sub.action_confirm()
        sub.write({"next_invoice_date": date(2026, 1, 1)})
        inv = sub._create_invoices()
        inv.action_post()
        today = fields.Date.context_today(sub)
        sub.write(
            {
                "last_invoice_date": today - timedelta(days=5),
                "next_invoice_date": today + timedelta(days=25),
            }
        )
        act = sub.prepare_upsell_order()
        upsell = self.env["sale.order"].browse(act["res_id"])
        up_line = upsell.order_line.filtered(lambda ln: ln.product_id == self.product)
        old_discount = up_line.discount
        # changing the upsell start date recomputes the prorated discount (draft/sent)
        upsell.write({"start_date": today - timedelta(days=15)})
        self.assertNotEqual(up_line.discount, old_discount)
        changed_discount = up_line.discount
        upsell.write({"plan_id": self.yearly.id})
        self.assertNotEqual(up_line.discount, changed_discount)
        # a confirmed upsell is no longer recomputed
        upsell.action_confirm()
        confirmed_discount = up_line.discount
        upsell.write({"start_date": today - timedelta(days=30)})
        self.assertEqual(up_line.discount, confirmed_discount)

    def test_r31_confirmed_manual_discount_preserved(self):
        sub = self._create_sub()
        sub.action_confirm()
        sub.write({"next_invoice_date": date(2026, 1, 1)})
        inv = sub._create_invoices()
        inv.action_post()
        today = fields.Date.context_today(sub)
        sub.write(
            {
                "last_invoice_date": today - timedelta(days=5),
                "next_invoice_date": today + timedelta(days=25),
            }
        )
        act = sub.prepare_upsell_order()
        upsell = self.env["sale.order"].browse(act["res_id"])
        upsell.action_confirm()
        up_line = sub.order_line.filtered(lambda ln: ln.product_id == self.product)[:1]
        up_line.write({"discount": 15.0})
        self.assertEqual(up_line.discount, 15.0)
        sub.write({"start_date": today - timedelta(days=20)})
        self.assertEqual(up_line.discount, 15.0)

    def test_r32_parent_link_stays_with_own_line(self):
        sub = self.env["sale.order"].create(
            {
                "partner_id": self.partner.id,
                "plan_id": self.plan.id,
                "is_subscription": True,
                "order_line": [
                    Command.create(
                        {
                            "product_id": self.product.id,
                            "name": "First node",
                            "product_uom_qty": 1.0,
                            "price_unit": 100.0,
                            "recurring_invoice": True,
                        }
                    ),
                    Command.create(
                        {
                            "product_id": self.product.id,
                            "name": "Middle node",
                            "product_uom_qty": 1.0,
                            "price_unit": 100.0,
                            "recurring_invoice": True,
                        }
                    ),
                    Command.create(
                        {
                            "product_id": self.product.id,
                            "name": "Last node",
                            "product_uom_qty": 1.0,
                            "price_unit": 100.0,
                            "recurring_invoice": True,
                        }
                    ),
                ],
            }
        )
        sub.action_confirm()
        sub.write({"next_invoice_date": date(2026, 1, 1)})
        inv = sub._create_invoices()
        inv.action_post()
        sub.write(
            {
                "last_invoice_date": date(2026, 1, 1),
                "next_invoice_date": date(2026, 1, 20),
            }
        )
        act = sub.prepare_upsell_order()
        upsell = self.env["sale.order"].browse(act["res_id"])
        parent_by_name = {ln.name: ln for ln in sub.order_line}
        for up_line in upsell.order_line.filtered(lambda ln: not ln.display_type):
            self.assertEqual(up_line.parent_line_id, parent_by_name[up_line.name])
        for name, new_qty in (("First node", 5.0), ("Middle node", 3.0), ("Last node", 4.0)):
            line = upsell.order_line.filtered(lambda ln, name=name: ln.name == name)
            line.write({"product_uom_qty": new_qty})
            self.assertEqual(line.parent_line_id, parent_by_name[name])
        upsell.action_confirm()
        # parent lines started with qty 1.0; confirming adds each edited upsell quantity
        # to the parent line of the same description
        self.assertEqual(parent_by_name["First node"].product_uom_qty, 1.0 + 5.0)
        self.assertEqual(parent_by_name["Middle node"].product_uom_qty, 1.0 + 3.0)
        self.assertEqual(parent_by_name["Last node"].product_uom_qty, 1.0 + 4.0)

    def test_r33_end_date_tracking_subtype(self):
        sub = self._create_sub()
        sub.action_confirm()
        sub.message_subscribe(partner_ids=[self.partner.id])
        # draft subscription end-date write posts an internal note without notifying followers
        draft_sub = self._create_sub(partner=self.partner2)
        self.env.cr.flush()
        draft_sub.write({"end_date": date(2027, 1, 1)})
        self.env.cr.flush()
        draft_msgs = draft_sub.message_ids.filtered(
            lambda msg: msg.message_type == "tracking" and "End Date" in (msg.body or "")
        )
        self.assertTrue(draft_msgs)
        self.assertTrue(all(msg.subtype_id == self.env.ref("mail.mt_note") for msg in draft_msgs))
        # running subscription end-date write uses the comment subtype (notifies followers)
        self.env.cr.flush()
        sub.write({"end_date": date(2027, 1, 1)})
        self.env.cr.flush()
        running_msgs = sub.message_ids.filtered(
            lambda msg: msg.message_type == "tracking" and "End Date" in (msg.body or "")
        )
        self.assertTrue(running_msgs)
        self.assertTrue(
            all(msg.subtype_id == self.env.ref("mail.mt_comment") for msg in running_msgs)
        )

    def test_r34_renewal_close_reason_always_renewed(self):
        sub = self._create_sub()
        sub.action_confirm()
        sub.write({"next_invoice_date": date(2026, 1, 1)})
        inv = sub._create_invoices()
        inv.action_post()
        # churn the parent first with the auto-close reason (unpaid), then renew it
        auto_reason = self.env.ref("sale_subscription.close_reason_auto_close")
        sub.set_close(close_reason_id=auto_reason.id, close_date=date(2026, 1, 15))
        self.assertEqual(sub.subscription_state, "6_churn")
        ren_act = sub.prepare_renewal_order()
        renewal = self.env["sale.order"].browse(ren_act["res_id"])
        renewal.action_confirm()
        self.assertEqual(sub.subscription_state, "5_renewed")
        renewed_reason = self.env.ref("sale_subscription.close_reason_renewed")
        self.assertEqual(sub.close_reason_id, renewed_reason)

    def test_r30_draft_invoice_cancelled_for_payment_transaction(self):
        provider = self.env["payment.provider"].create(
            {"name": "Dummy 048 Provider", "code": "none", "is_published": True}
        )
        method = self.env["payment.method"].create(
            {"name": "Dummy 048 Method", "code": "dummy048", "provider_id": provider.id}
        )
        sub = self._create_sub()
        sub.action_confirm()
        draft_inv = sub._create_invoices()
        self.assertEqual(draft_inv.state, "draft")
        tx = self.env["payment.transaction"].create(
            {
                "provider_id": provider.id,
                "payment_method_id": method.id,
                "amount": sub.amount_total,
                "currency_id": sub.currency_id.id,
                "partner_id": sub.partner_id.id,
                "reference": "SUB-TX-048",
                "operation": "online_token",
                "sale_order_ids": [Command.set(sub.ids)],
            }
        )
        self.assertIn(sub, tx.sale_order_ids)
        # a subscription transaction to be invoiced cancels the linked draft invoice first
        tx._cancel_subscription_draft_invoices()
        self.assertEqual(draft_inv.state, "cancel")

    def test_r30_non_subscription_order_untouched(self):
        provider = self.env["payment.provider"].create(
            {"name": "Dummy 048 Provider 2", "code": "none", "is_published": True}
        )
        method = self.env["payment.method"].create(
            {"name": "Dummy 048 Method 2", "code": "dummy048b", "provider_id": provider.id}
        )
        regular = self.env["sale.order"].create(
            {
                "partner_id": self.partner.id,
                "order_line": [
                    Command.create(
                        {
                            "product_id": self.product2.id,
                            "product_uom_qty": 1.0,
                            "price_unit": 50.0,
                        }
                    )
                ],
            }
        )
        regular.action_confirm()
        draft_inv = regular._create_invoices()
        tx = self.env["payment.transaction"].create(
            {
                "provider_id": provider.id,
                "payment_method_id": method.id,
                "amount": regular.amount_total,
                "currency_id": regular.currency_id.id,
                "partner_id": regular.partner_id.id,
                "reference": "REG-TX-048",
                "operation": "online_token",
                "sale_order_ids": [Command.set(regular.ids)],
            }
        )
        tx._cancel_subscription_draft_invoices()
        self.assertEqual(draft_inv.state, "draft")
