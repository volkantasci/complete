# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date
from unittest.mock import patch

from odoo import Command, fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tools import mute_logger
from psycopg2 import IntegrityError


class CommissionCommon(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.currency = cls.company.currency_id
        cls.cat_goods = cls.env["product.category"].create({"name": "Goods"})
        cls.cat_subscriptions = cls.env["product.category"].create(
            {"name": "Goods / Software Subscriptions", "parent_id": cls.cat_goods.id}
        )
        cls.cat_other = cls.env["product.category"].create({"name": "Services"})
        cls.product_subscription = cls.env["product.product"].create(
            {
                "name": "Cloud ERP Enterprise Seat",
                "type": "service",
                "list_price": 240.0,
                "categ_id": cls.cat_subscriptions.id,
                "recurring_invoice": True,
            }
        )
        cls.product_onboarding = cls.env["product.product"].create(
            {
                "name": "Dedicated Onboarding Pack",
                "type": "service",
                "list_price": 1500.0,
                "categ_id": cls.cat_goods.id,
            }
        )
        cls.commission_plan = cls.env["commission.plan"].create(
            {
                "name": "Gold Reseller Plan",
                "product_id": cls.env.ref("partner_commission.product_commission").id,
            }
        )
        cls.rule_subscriptions = cls.env["commission.rule"].create(
            {
                "plan_id": cls.commission_plan.id,
                "category_id": cls.cat_subscriptions.id,
                "rate": 20.0,
            }
        )
        cls.rule_goods = cls.env["commission.rule"].create(
            {
                "plan_id": cls.commission_plan.id,
                "category_id": cls.cat_goods.id,
                "rate": 10.0,
            }
        )
        cls.grade = cls.env["res.partner.grade"].create(
            {
                "name": "Gold Partner",
                "default_commission_plan_id": cls.commission_plan.id,
            }
        )
        cls.reseller = cls.env["res.partner"].create(
            {
                "name": "Apex Channel Partners",
                "email": "apex@example.com",
                "grade_id": cls.grade.id,
                "commission_plan_id": cls.commission_plan.id,
            }
        )
        cls.customer = cls.env["res.partner"].create(
            {"name": "Helios Logistics Corp", "email": "billing@example.com"}
        )

    def _new_plan(self, name):
        return self.env["commission.plan"].create({"name": name})

    def _make_order(self, lines=None, **extra):
        if lines is None:
            lines = [
                Command.create(
                    {
                        "product_id": self.product_subscription.id,
                        "product_uom_qty": 10.0,
                        "price_unit": 240.0,
                    }
                ),
                Command.create(
                    {
                        "product_id": self.product_onboarding.id,
                        "product_uom_qty": 1.0,
                        "price_unit": 1500.0,
                    }
                ),
            ]
        vals = {
            "partner_id": self.customer.id,
            "referrer_id": self.reseller.id,
            "order_line": lines,
        }
        vals.update(extra)
        return self.env["sale.order"].create(vals)

    def _pay_invoice(self, invoice) -> None:
        if invoice.state == "draft":
            invoice.action_post()
        bank_journal = self.env["account.journal"].search(
            [("type", "=", "bank"), ("company_id", "=", invoice.company_id.id)],
            limit=1,
        )
        wizard = (
            self.env["account.payment.register"]
            .with_context(active_model="account.move", active_ids=invoice.ids)
            .create({"journal_id": bank_journal.id if bank_journal else False})
        )
        wizard.action_create_payments()
        invoice.invalidate_recordset()


@tagged("post_install", "-at_install")
class TestCommissionPlans(CommissionCommon):
    @mute_logger("odoo.sql_db")
    def test_rule_constraints_and_onchange(self):
        self.assertEqual(
            self._new_plan("Default product plan").product_id,
            self.env.ref("partner_commission.product_commission"),
        )
        rule = self.env["commission.rule"].new(
            {
                "plan_id": self.commission_plan.id,
                "category_id": self.cat_other.id,
                "rate": 5.0,
                "is_capped": True,
                "max_commission": 100.0,
            }
        )
        rule.is_capped = False
        rule._onchange_is_capped()
        self.assertEqual(rule.max_commission, 0.0)

        with self.assertRaises((ValidationError, IntegrityError)), self.cr.savepoint():
            self.env["commission.rule"].create(
                {
                    "plan_id": self.commission_plan.id,
                    "category_id": self.cat_other.id,
                    "rate": -1.0,
                }
            )
        self.env.flush_all()
        with self.assertRaises((ValidationError, IntegrityError)), self.cr.savepoint():
            self.env["commission.rule"].create(
                {
                    "plan_id": self.commission_plan.id,
                    "category_id": self.cat_other.id,
                    "rate": 101.0,
                }
            )
        self.env.flush_all()
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.env["commission.rule"].create(
                {
                    "plan_id": self.commission_plan.id,
                    "category_id": self.cat_goods.id,
                    "product_id": self.product_subscription.id,
                    "rate": 5.0,
                }
            )
            self.env.flush_all()
        with self.assertRaises((ValidationError, IntegrityError)), self.cr.savepoint():
            self.env["commission.rule"].create(
                {
                    "plan_id": self.commission_plan.id,
                    "category_id": self.cat_subscriptions.id,
                    "rate": 30.0,
                }
            )
            self.env.flush_all()

    def test_rule_matching_precedence(self):
        plan = self._new_plan("Matching Plan")
        parent_rule = self.env["commission.rule"].create(
            {
                "plan_id": plan.id,
                "category_id": self.cat_goods.id,
                "rate": 5.0,
                "sequence": 10,
            }
        )
        child_rule = self.env["commission.rule"].create(
            {
                "plan_id": plan.id,
                "category_id": self.cat_subscriptions.id,
                "rate": 10.0,
                "sequence": 10,
            }
        )
        self.assertEqual(
            plan._match_rules(self.product_subscription, False, False), child_rule
        )
        self.assertEqual(
            plan._match_rules(self.product_onboarding, False, False), parent_rule
        )
        product_child = self.env["product.product"].create(
            {
                "name": "Child Product",
                "type": "service",
                "categ_id": self.cat_subscriptions.id,
            }
        )
        product_rule = self.env["commission.rule"].create(
            {
                "plan_id": plan.id,
                "category_id": self.cat_subscriptions.id,
                "product_id": product_child.id,
                "rate": 15.0,
                "sequence": 20,
            }
        )
        self.assertEqual(plan._match_rules(product_child, False, False), child_rule)
        product_rule.sequence = 1
        self.assertEqual(plan._match_rules(product_child, False, False), product_rule)

        template = self.env["sale.order.template"].create(
            {"name": "Reseller Quotation", "template_type": "quotation"}
        )
        pricelist = self.env["product.pricelist"].create({"name": "Reseller Pricelist"})
        template_rule = self.env["commission.rule"].create(
            {
                "plan_id": plan.id,
                "category_id": self.cat_goods.id,
                "template_id": template.id,
                "rate": 12.0,
                "sequence": 1,
            }
        )
        pricelist_rule = self.env["commission.rule"].create(
            {
                "plan_id": plan.id,
                "category_id": self.cat_goods.id,
                "pricelist_id": pricelist.id,
                "rate": 14.0,
                "sequence": 1,
            }
        )
        self.assertEqual(
            plan._match_rules(self.product_onboarding, template, False), template_rule
        )
        self.assertEqual(
            plan._match_rules(self.product_onboarding, False, pricelist), pricelist_rule
        )
        self.assertEqual(
            plan._match_rules(self.product_onboarding, False, False), parent_rule
        )

    def test_order_commission_preview_and_freeze(self):
        order = self._make_order()
        self.assertEqual(order.commission_plan_id, self.commission_plan)
        self.assertAlmostEqual(order.commission, 630.0, places=2)

        capped_plan = self._new_plan("Capped Plan")
        self.env["commission.rule"].create(
            {
                "plan_id": capped_plan.id,
                "category_id": self.cat_goods.id,
                "rate": 10.0,
                "is_capped": True,
                "max_commission": 100.0,
            }
        )
        capped_reseller = self.env["res.partner"].create(
            {
                "name": "Capped Reseller",
                "grade_id": self.grade.id,
                "commission_plan_id": capped_plan.id,
            }
        )
        capped_order = self._make_order(
            lines=[
                Command.create(
                    {
                        "product_id": self.product_onboarding.id,
                        "product_uom_qty": 1.0,
                        "price_unit": 1500.0,
                    }
                )
            ],
            referrer_id=capped_reseller.id,
        )
        self.assertAlmostEqual(capped_order.commission, 100.0, places=2)

        plan_two = self._new_plan("Unfrozen Target Plan")
        unfrozen_sub = self._make_order(is_subscription=True)
        self.assertEqual(unfrozen_sub.commission_plan_id, self.commission_plan)
        self.reseller.commission_plan_id = plan_two
        self.env.flush_all()
        unfrozen_sub.invalidate_recordset()
        self.assertEqual(unfrozen_sub.commission_plan_id, plan_two)

        self.reseller.commission_plan_id = self.commission_plan
        self.env.flush_all()
        frozen_sub = self._make_order(is_subscription=True)
        self.assertEqual(frozen_sub.commission_plan_id, self.commission_plan)
        frozen_sub.commission_plan_frozen = True
        self.reseller.commission_plan_id = plan_two
        self.env.flush_all()
        frozen_sub.invalidate_recordset()
        self.assertEqual(frozen_sub.commission_plan_id, self.commission_plan)
        self.reseller.commission_plan_id = self.commission_plan

        manual_order = self._make_order()
        manual_order.commission_plan_id = plan_two
        self.assertTrue(manual_order.commission_plan_frozen)
        self.assertEqual(manual_order.commission_plan_id, plan_two)

    def test_upsell_and_renewal_propagate_commission(self):
        sub_plan = self.env["sale.subscription.plan"].create(
            {
                "name": "Monthly Plan",
                "billing_period_value": 1,
                "billing_period_unit": "month",
            }
        )
        plan_two = self._new_plan("Renewal Plan")
        order = self._make_order(
            is_subscription=True,
            plan_id=sub_plan.id,
            order_line=[
                Command.create(
                    {
                        "product_id": self.product_subscription.id,
                        "product_uom_qty": 1.0,
                        "price_unit": 300.0,
                        "recurring_invoice": True,
                    }
                )
            ],
        )
        order.action_confirm()
        order._create_recurring_invoice(automatic=True)
        order.commission_plan_id = plan_two
        self.assertTrue(order.commission_plan_frozen)

        upsell_action = order.prepare_upsell_order()
        upsell = self.env["sale.order"].browse(upsell_action["res_id"])
        self.assertEqual(upsell.referrer_id, self.reseller)
        self.assertEqual(upsell.commission_plan_id, plan_two)
        self.assertTrue(upsell.commission_plan_frozen)

        renewal_action = order.prepare_renewal_order()
        renewal = self.env["sale.order"].browse(renewal_action["res_id"])
        self.assertEqual(renewal.referrer_id, self.reseller)
        self.assertEqual(renewal.commission_plan_id, plan_two)
        self.assertTrue(renewal.commission_plan_frozen)

    def test_partnership_lifecycle_sync(self):
        partnership_product = self.env["product.product"].create(
            {
                "name": "Reseller Partnership",
                "type": "service",
                "service_tracking": "partnership",
                "grade_id": self.grade.id,
                "list_price": 100.0,
            }
        )
        partner_reseller = self.env["res.partner"].create({"name": "Lifecycle Reseller"})
        order = self.env["sale.order"].create(
            {
                "partner_id": partner_reseller.id,
                "is_subscription": True,
                "order_line": [
                    Command.create(
                        {
                            "product_id": partnership_product.id,
                            "product_uom_qty": 1.0,
                            "price_unit": 100.0,
                        }
                    )
                ],
            }
        )
        order.action_confirm()
        self.assertEqual(partner_reseller.grade_id, self.grade)
        self.assertEqual(partner_reseller.commission_plan_id, self.commission_plan)
        order.set_close(skip_invoice_check=True)
        self.assertFalse(partner_reseller.commission_plan_id)
        order.set_open()
        self.assertEqual(partner_reseller.commission_plan_id, self.commission_plan)

    def test_partner_grade_onchange(self):
        partner = self.env["res.partner"].create({"name": "Grade Change Reseller"})
        partner.grade_id = self.grade
        partner.commission_plan_id = False
        partner._onchange_grade_id()
        self.assertEqual(partner.commission_plan_id, self.commission_plan)

    def test_regular_order_cancel_close_preserve_partner_plan(self):
        partner_reseller = self.env["res.partner"].create(
            {
                "name": "Regular Reseller",
                "grade_id": self.grade.id,
                "commission_plan_id": self.commission_plan.id,
            }
        )
        regular_order = self.env["sale.order"].create(
            {
                "partner_id": partner_reseller.id,
                "order_line": [
                    Command.create(
                        {
                            "product_id": self.product_onboarding.id,
                            "product_uom_qty": 1.0,
                            "price_unit": 1500.0,
                        }
                    )
                ],
            }
        )
        self.assertFalse(regular_order.assigned_grade_id)
        regular_order.action_cancel()
        self.assertEqual(partner_reseller.commission_plan_id, self.commission_plan)

        sub_plan = self.env["sale.subscription.plan"].create(
            {
                "name": "Regular Reseller Plan",
                "billing_period_value": 1,
                "billing_period_unit": "month",
            }
        )
        subscription_order = self._make_order(
            partner_id=partner_reseller.id,
            is_subscription=True,
            plan_id=sub_plan.id,
            order_line=[
                Command.create(
                    {
                        "product_id": self.product_subscription.id,
                        "product_uom_qty": 1.0,
                        "price_unit": 300.0,
                        "recurring_invoice": True,
                    }
                )
            ],
        )
        subscription_order.action_confirm()
        self.assertFalse(subscription_order.assigned_grade_id)
        subscription_order.set_close(skip_invoice_check=True)
        self.assertEqual(partner_reseller.commission_plan_id, self.commission_plan)


@tagged("post_install", "-at_install")
class TestCommissionPurchaseOrders(CommissionCommon):
    def _create_invoice_for_order(self, order):
        invoice = order._create_invoices()
        invoice.action_post()
        self.assertEqual(invoice.referrer_id, self.reseller)
        return invoice

    def test_invoice_payment_creates_and_appends_commission_po(self):
        order = self._make_order()
        order.action_confirm()
        invoice = self._create_invoice_for_order(order)
        self._pay_invoice(invoice)

        purchase_orders = self.env["purchase.order"].search(
            [("purchase_type", "=", "commission"), ("partner_id", "=", self.reseller.id)]
        )
        self.assertEqual(len(purchase_orders), 1)
        purchase_order = purchase_orders
        self.assertEqual(purchase_order.state, "draft")
        self.assertEqual(purchase_order.currency_id, invoice.currency_id)
        self.assertEqual(len(purchase_order.order_line.ids), 1)
        line = purchase_order.order_line
        self.assertAlmostEqual(line.price_unit, 630.0, places=2)
        self.assertEqual(line.product_qty, 1.0)
        self.assertEqual(line.qty_received, 1.0)
        self.assertEqual(invoice.commission_po_line_id, line)
        self.assertIn("INV", line.name)
        self.assertEqual(purchase_order.invoice_commission_count, 1)
        self.assertTrue(purchase_order.message_ids.filtered(lambda m: "INV" in (m.body or "")))

        action = purchase_order.action_view_customer_invoices()
        self.assertEqual(action["res_model"], "account.move")
        self.assertEqual(action.get("res_id"), invoice.id)

        second_order = self._make_order(
            lines=[
                Command.create(
                    {
                        "product_id": self.product_onboarding.id,
                        "product_uom_qty": 1.0,
                        "price_unit": 1000.0,
                    }
                )
            ]
        )
        second_order.action_confirm()
        second_invoice = self._create_invoice_for_order(second_order)
        self._pay_invoice(second_invoice)
        self.assertEqual(len(purchase_order.order_line.ids), 2)
        self.assertAlmostEqual(purchase_order.amount_total, 730.0, places=2)
        self.assertEqual(purchase_order.invoice_commission_count, 2)

    def test_credit_note_reversal_and_warning(self):
        order = self._make_order(
            lines=[
                Command.create(
                    {
                        "product_id": self.product_onboarding.id,
                        "product_uom_qty": 1.0,
                        "price_unit": 1000.0,
                    }
                )
            ]
        )
        order.action_confirm()
        invoice = self._create_invoice_for_order(order)
        self._pay_invoice(invoice)
        purchase_order = invoice.commission_po_line_id.order_id
        initial_line_count = len(purchase_order.order_line)

        refund = invoice._reverse_moves()
        self.assertEqual(refund.referrer_id, self.reseller)
        refund.action_post()
        self._pay_invoice(refund)
        self.assertEqual(len(purchase_order.order_line), initial_line_count + 1)
        negative_line = purchase_order.order_line.filtered(
            lambda line: line.price_unit < 0
        )
        self.assertEqual(len(negative_line), 1)
        self.assertAlmostEqual(negative_line.price_unit, -100.0, places=2)
        self.assertEqual(refund.commission_po_line_id, negative_line)

        plain_order = self.env["sale.order"].create(
            {
                "partner_id": self.customer.id,
                "order_line": [
                    Command.create(
                        {
                            "product_id": self.product_onboarding.id,
                            "product_uom_qty": 1.0,
                            "price_unit": 500.0,
                        }
                    )
                ],
            }
        )
        plain_order.action_confirm()
        plain_invoice = plain_order._create_invoices()
        plain_invoice.action_post()
        self._pay_invoice(plain_invoice)
        plain_refund = plain_invoice._reverse_moves()
        plain_refund.action_post()
        self._pay_invoice(plain_refund)
        self.assertFalse(plain_refund.commission_po_line_id)
        self.assertEqual(len(purchase_order.order_line), initial_line_count + 1)

        reset_refund = invoice._reverse_moves()
        reset_refund.action_post()
        reset_refund.button_draft()
        self.assertTrue(
            reset_refund.message_ids.filtered(
                lambda m: "commission purchase order" in (m.body or "").lower()
            )
        )

    def test_cron_confirmation_frequency_and_minimum(self):
        commission_product = self.env.ref("partner_commission.product_commission")
        company = self.env.company

        def make_po(price, purchase_type="commission"):
            return self.env["purchase.order"].create(
                {
                    "partner_id": self.reseller.id,
                    "company_id": company.id,
                    "currency_id": self.currency.id,
                    "purchase_type": purchase_type,
                    "order_line": [
                        Command.create(
                            {
                                "product_id": commission_product.id,
                                "name": "Commission",
                                "product_qty": 1.0,
                                "price_unit": price,
                                "date_planned": fields.Datetime.now(),
                                "uom_id": commission_product.uom_id.id,
                            }
                        )
                    ],
                }
            )

        company.write(
            {
                "commission_automatic_po_frequency": "monthly",
                "commission_po_minimum": 100.0,
            }
        )
        due_po = make_po(500.0)
        small_po = make_po(50.0)
        procurement_po = make_po(500.0, purchase_type="procurement")
        with patch.object(
            fields.Date, "context_today", return_value=date(2027, 1, 1)
        ):
            self.env["purchase.order"]._cron_confirm_purchase_orders()
        self.assertEqual(due_po.state, "purchase")
        self.assertEqual(small_po.state, "draft")
        self.assertEqual(procurement_po.state, "draft")
        self.assertTrue(
            self.env["mail.mail"].search_count(
                [("model", "=", "purchase.order"), ("res_id", "=", due_po.id)]
            )
        )

        company.commission_automatic_po_frequency = "manually"
        manual_po = make_po(500.0)
        with patch.object(
            fields.Date, "context_today", return_value=date(2027, 1, 1)
        ):
            self.env["purchase.order"]._cron_confirm_purchase_orders()
        self.assertEqual(manual_po.state, "draft")

        company.commission_automatic_po_frequency = "weekly"
        monday_po = make_po(500.0)
        with patch.object(
            fields.Date, "context_today", return_value=date(2027, 1, 4)
        ):
            self.env["purchase.order"]._cron_confirm_purchase_orders()
        self.assertEqual(monday_po.state, "purchase")
        tuesday_po = make_po(500.0)
        with patch.object(
            fields.Date, "context_today", return_value=date(2027, 1, 5)
        ):
            self.env["purchase.order"]._cron_confirm_purchase_orders()
        self.assertEqual(tuesday_po.state, "draft")

        company.commission_automatic_po_frequency = "quarterly"
        quarterly_po = make_po(500.0)
        with patch.object(
            fields.Date, "context_today", return_value=date(2027, 4, 1)
        ):
            self.env["purchase.order"]._cron_confirm_purchase_orders()
        self.assertEqual(quarterly_po.state, "purchase")


@tagged("post_install", "-at_install")
class TestCommissionAccessAndCoexistence(CommissionCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_b = cls.env["res.company"].create(
            {"name": "Company B", "currency_id": cls.currency.id}
        )
        cls.env.user.company_ids = [(4, cls.company_b.id)]
        cls.group_commission_user = cls.env.ref(
            "partner_commission.group_commission_user"
        )
        cls.group_commission_manager = cls.env.ref(
            "partner_commission.group_commission_manager"
        )
        cls.user_own = cls.env["res.users"].create(
            {
                "name": "Commission Own Docs",
                "login": "commission_own_d8",
                "company_id": cls.company.id,
                "company_ids": [(6, 0, [cls.company.id, cls.company_b.id])],
                "group_ids": [
                    Command.set(
                        [
                            cls.env.ref("base.group_user").id,
                            cls.group_commission_user.id,
                        ]
                    )
                ],
            }
        )
        cls.user_all = cls.env["res.users"].create(
            {
                "name": "Commission All Docs",
                "login": "commission_all_d8",
                "company_id": cls.company.id,
                "company_ids": [(6, 0, [cls.company.id, cls.company_b.id])],
                "group_ids": [
                    Command.set(
                        [
                            cls.env.ref("base.group_user").id,
                            cls.group_commission_manager.id,
                        ]
                    )
                ],
            }
        )
        cls.user_sales_manager = cls.env["res.users"].create(
            {
                "name": "Commission Sales Manager",
                "login": "commission_manager_d8",
                "company_id": cls.company.id,
                "group_ids": [
                    Command.set(
                        [
                            cls.env.ref("base.group_user").id,
                            cls.env.ref("sales_team.group_sale_manager").id,
                        ]
                    )
                ],
            }
        )
        cls.user_purchase = cls.env["res.users"].create(
            {
                "name": "Commission Purchase User",
                "login": "commission_purchase_d8",
                "company_id": cls.company.id,
                "company_ids": [(6, 0, [cls.company.id, cls.company_b.id])],
                "group_ids": [
                    Command.set(
                        [
                            cls.env.ref("base.group_user").id,
                            cls.env.ref("purchase.group_purchase_user").id,
                        ]
                    )
                ],
            }
        )

    def _create_po(self, company, user=None, purchase_type="commission", follower=None):
        commission_product = self.env.ref("partner_commission.product_commission")
        purchase_order = self.env["purchase.order"].create(
            {
                "partner_id": self.reseller.id,
                "company_id": company.id,
                "currency_id": company.currency_id.id,
                "purchase_type": purchase_type,
                "user_id": user.id if user else False,
                "order_line": [
                    Command.create(
                        {
                            "product_id": commission_product.id,
                            "name": "Commission",
                            "product_qty": 1.0,
                            "price_unit": 50.0,
                            "date_planned": fields.Datetime.now(),
                            "uom_id": commission_product.uom_id.id,
                        }
                    )
                ],
            }
        )
        if follower:
            purchase_order.message_subscribe(partner_ids=follower.partner_id.ids)
        return purchase_order

    def test_rbac_and_company_rules(self):
        own_po = self._create_po(self.company, user=self.user_own)
        follower_po = self._create_po(self.company, follower=self.user_own)
        other_po = self._create_po(self.company)
        procurement_po = self._create_po(self.company, purchase_type="procurement")
        b_po = self._create_po(self.company_b, user=self.user_own)
        all_commission = own_po | follower_po | other_po | b_po

        visible_own = (
            self.env["purchase.order"]
            .with_user(self.user_own)
            .search([("id", "in", all_commission.ids + procurement_po.ids)])
        )
        self.assertEqual(set(visible_own.ids), set((own_po | follower_po | b_po).ids))
        self.assertNotIn(procurement_po.id, visible_own.ids)
        with self.assertRaises(AccessError):
            own_po.with_user(self.user_own).write({"partner_ref": "no"})

        visible_all = (
            self.env["purchase.order"]
            .with_user(self.user_all)
            .search([("id", "in", all_commission.ids + procurement_po.ids)])
        )
        self.assertEqual(set(visible_all.ids), set(all_commission.ids))
        with self.assertRaises(AccessError):
            all_commission[:1].with_user(self.user_all).write({"partner_ref": "no"})

        purchase_visible = (
            self.env["purchase.order"]
            .with_user(self.user_purchase)
            .search([("id", "in", all_commission.ids + procurement_po.ids)])
        )
        self.assertEqual(set(purchase_visible.ids), set((all_commission | procurement_po).ids))
        purchase_visible[:1].with_user(self.user_purchase).write(
            {"partner_ref": "purchase-ref"}
        )

        with self.assertRaises(AccessError):
            self.commission_plan.with_user(self.user_own).write({"name": "Denied"})
        with self.assertRaises(AccessError):
            self.rule_goods.with_user(self.user_own).write({"rate": 1.0})
        self.commission_plan.with_user(self.user_sales_manager).write(
            {"name": "Gold Reseller Plan"}
        )
        self.rule_goods.with_user(self.user_sales_manager).write({"rate": 10.0})

        self.assertTrue(
            self.env["ir.module.module"]
            .sudo()
            .search([("name", "=", "partner_commission"), ("state", "=", "installed")])
        )
        self.assertEqual(self.env["sale.report"]._fields["referrer_id"].comodel_name, "res.partner")
        self.assertEqual(
            self.env["sale.subscription.report"]._fields["commission_plan_id"].comodel_name,
            "commission.plan",
        )

    def test_lead_quotation_context_and_views(self):
        lead = self.env["crm.lead"].create(
            {
                "name": "Reseller Opportunity",
                "partner_assigned_id": self.reseller.id,
            }
        )
        action = lead.action_new_quotation()
        self.assertEqual(action["context"].get("default_referrer_id"), self.reseller.id)

        form_view = self.env.ref(
            "partner_commission.view_move_form_inherit_partner_commission"
        )
        self.assertIn("referrer_id", form_view.arch_db)
        search_view = self.env.ref(
            "partner_commission.account_move_view_search_inherit_partner_commission"
        )
        self.assertIn("referrer_id", search_view.arch_db)
        purchase_view = self.env.ref(
            "partner_commission.purchase_order_form_inherit_partner_commission"
        )
        self.assertIn("action_view_customer_invoices", purchase_view.arch_db)
        self.assertIn("edit_square", purchase_view.arch_db)
        settings_view = self.env.ref("partner_commission.res_config_settings_view_form")
        self.assertIn("Partners Commissions", settings_view.arch_db)
        self.assertIn("commission_po_minimum", settings_view.arch_db)
        partner_view = self.env.ref(
            "partner_commission.view_crm_partner_assign_form_inherit_partner_commission"
        )
        self.assertIn("commission_plan_id", partner_view.arch_db)
        grade_view = self.env.ref(
            "partner_commission.view_partner_grade_form_inherit_partner_commission"
        )
        self.assertIn("default_commission_plan_id", grade_view.arch_db)
        sale_view = self.env.ref(
            "partner_commission.sale_order_form_quote_inherit_partner_commission"
        )
        self.assertIn("commission_plan_frozen", sale_view.arch_db)
        self.assertIn("commission", sale_view.arch_db)
        menu = self.env.ref("partner_commission.menu_commission_plans")
        self.assertEqual(menu.parent_id, self.env.ref("partnership.crm_menu_partners"))
        self.assertEqual(menu.sequence, 10)
        cron = self.env.ref("partner_commission.cron_confirm_purchase_orders")
        self.assertEqual(cron.model_id.model, "purchase.order")
        self.assertIn("_cron_confirm_purchase_orders", cron.code)
        product = self.env.ref("partner_commission.product_commission")
        self.assertTrue(product.purchase_ok)
        self.assertEqual(product.type, "service", "Commission product must be a service.")

        order = self._make_order()
        line = order.order_line[:1]
        self.assertEqual(line._get_additional_domain_for_purchase_order_line(), [])

        report_view_ids = [
            "sale_report_search",
            "sale_subscription_report_search",
            "sale_order_log_search",
        ]
        for xml_id in report_view_ids:
            view = self.env.ref("partner_commission." + xml_id)
            self.assertIn("referrer_id", view.arch_db)
            self.assertIn("commission_plan_id", view.arch_db)


@tagged("post_install", "-at_install")
class TestCommissionReports(CommissionCommon):
    def test_report_dimensions(self):
        order = self._make_order()
        order.action_confirm()
        report_rows = self.env["sale.report"].search_read(
            [("referrer_id", "=", self.reseller.id)],
            ["referrer_id", "commission_plan_id"],
        )
        self.assertTrue(report_rows)
        self.assertTrue(all(row["referrer_id"][0] == self.reseller.id for row in report_rows))

        sub_plan = self.env["sale.subscription.plan"].create(
            {
                "name": "Report Monthly Plan",
                "billing_period_value": 1,
                "billing_period_unit": "month",
            }
        )
        subscription = self._make_order(
            is_subscription=True,
            plan_id=sub_plan.id,
            order_line=[
                Command.create(
                    {
                        "product_id": self.product_subscription.id,
                        "product_uom_qty": 1.0,
                        "price_unit": 300.0,
                        "recurring_invoice": True,
                    }
                )
            ],
        )
        subscription.action_confirm()
        subscription_rows = self.env["sale.subscription.report"].search_read(
            [("referrer_id", "=", self.reseller.id)],
            ["referrer_id", "commission_plan_id"],
        )
        self.assertTrue(subscription_rows)
        log_rows = self.env["sale.order.log.report"].search_read(
            [("order_id", "=", subscription.id)],
            ["order_id", "referrer_id", "commission_plan_id"],
        )
        self.assertTrue(log_rows)
        self.assertEqual(log_rows[0]["referrer_id"][0], self.reseller.id)
        self.assertEqual(
            log_rows[0]["commission_plan_id"][0], self.commission_plan.id
        )
