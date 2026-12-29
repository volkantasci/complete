# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date
from unittest.mock import patch

from odoo import Command, fields
from odoo.addons.http_routing.tests.common import MockRequest
from odoo.exceptions import AccessError
from odoo.tests import Form, TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestSubscriptionR35R44(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create(
            {"name": "R35-44 Customer", "email": "r3544@example.test"}
        )
        cls.plan = cls.env["sale.subscription.plan"].create(
            {
                "name": "R35 Monthly",
                "billing_period_value": 1,
                "billing_period_unit": "month",
                "auto_close_limit": 15,
            }
        )
        cls.yearly = cls.env["sale.subscription.plan"].create(
            {
                "name": "R35 Yearly",
                "billing_period_value": 1,
                "billing_period_unit": "year",
            }
        )
        cls.product = cls.env["product.product"].create(
            {
                "name": "R35 Managed Node",
                "type": "service",
                "recurring_invoice": True,
                "list_price": 100.0,
            }
        )

    def _create_sub(self, plan=None, qty=1.0, price=100.0):
        return self.env["sale.order"].create(
            {
                "partner_id": self.partner.id,
                "plan_id": (plan or self.plan).id,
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

    # R35
    def test_r35_future_next_invoice_aligned_and_capped(self):
        aligned_month = self.env["sale.subscription.plan"].create(
            {
                "name": "Aligned Month",
                "billing_period_value": 1,
                "billing_period_unit": "month",
                "billing_first_day": True,
            }
        )
        aligned_year = self.env["sale.subscription.plan"].create(
            {
                "name": "Aligned Year",
                "billing_period_value": 1,
                "billing_period_unit": "year",
                "billing_first_day": True,
            }
        )
        sub = self._create_sub(aligned_month)
        sub.write({"next_invoice_date": date(2026, 1, 15)})
        self.assertEqual(sub._get_future_next_invoice_date(), date(2026, 1, 31))
        self.assertEqual(sub.next_invoice_date, date(2026, 1, 15))
        ysub = self._create_sub(aligned_year)
        ysub.write({"next_invoice_date": date(2026, 1, 15)})
        self.assertEqual(ysub._get_future_next_invoice_date(), date(2026, 12, 31))
        sub.write({"end_date": date(2026, 1, 20)})
        self.assertEqual(sub._get_future_next_invoice_date(), date(2026, 1, 20))
        # Non-aligned base computation.
        plain = self._create_sub(self.plan)
        plain.write({"next_invoice_date": date(2026, 1, 15)})
        self.assertEqual(plain._get_future_next_invoice_date(), date(2026, 2, 14))

    # R38
    def test_r38_plan_rule_domain_active_templates_and_plain_client_domain(self):
        tmpl_active = self.env["product.template"].create(
            {"name": "Active Rule Template", "type": "service", "recurring_invoice": True}
        )
        tmpl_inactive = self.env["product.template"].create(
            {"name": "Inactive Rule Template", "type": "service", "recurring_invoice": True}
        )
        tmpl_inactive.active = False
        item_active = self.env["product.pricelist.item"].create(
            {
                "pricelist_id": False,
                "applied_on": "1_product",
                "product_tmpl_id": tmpl_active.id,
                "plan_id": self.plan.id,
                "compute_price": "fixed",
                "fixed_price": 10.0,
            }
        )
        item_inactive = self.env["product.pricelist.item"].create(
            {
                "pricelist_id": False,
                "applied_on": "1_product",
                "product_tmpl_id": tmpl_inactive.id,
                "plan_id": self.plan.id,
                "compute_price": "fixed",
                "fixed_price": 11.0,
            }
        )
        item_no_tmpl = self.env["product.pricelist.item"].create(
            {
                "pricelist_id": False,
                "applied_on": "3_global",
                "plan_id": self.plan.id,
                "compute_price": "fixed",
                "fixed_price": 12.0,
            }
        )
        self.env.invalidate_all()
        self.assertIn(item_active, self.plan.subscription_rule_ids)
        self.assertIn(item_no_tmpl, self.plan.subscription_rule_ids)
        self.assertNotIn(item_inactive, self.plan.subscription_rule_ids)
        desc = self.plan.fields_get(["subscription_rule_ids"])["subscription_rule_ids"]
        self.assertEqual(
            desc["domain"],
            [
                ("plan_id", "!=", False),
                "|",
                ("product_tmpl_id", "=", False),
                ("product_tmpl_id.active", "=", True),
            ],
        )

    # R39
    def test_r39_report_currency_conversion_and_rate_grouping(self):
        usd = self.env.ref("base.USD")
        eur = self.env.ref("base.EUR")
        usd_cmp = self.env["res.company"].sudo().create({"name": "R39 USD", "currency_id": usd.id})
        eur_cmp = self.env["res.company"].sudo().create({"name": "R39 EUR", "currency_id": eur.id})
        today = fields.Date.today()
        self.env["res.currency.rate"].sudo().create(
            {
                "name": today,
                "currency_id": eur.id,
                "company_id": usd_cmp.id,
                "rate": 2.0,
            }
        )
        self.env["res.currency.rate"].sudo().create(
            {
                "name": today,
                "currency_id": eur.id,
                "company_id": eur_cmp.id,
                "rate": 1.0,
            }
        )
        self.env.user.company_ids += usd_cmp | eur_cmp
        product = self.env["product.product"].create(
            {
                "name": "R39 Report Product",
                "type": "service",
                "recurring_invoice": True,
                "list_price": 100.0,
            }
        )
        order = (
            self.env["sale.order"]
            .with_company(eur_cmp)
            .create(
                {
                    "partner_id": self.partner.id,
                    "company_id": eur_cmp.id,
                    "currency_id": eur.id,
                    "pricelist_id": False,
                    "plan_id": self.plan.id,
                    "is_subscription": True,
                    "order_line": [
                        Command.create(
                            {
                                "product_id": product.id,
                                "product_uom_qty": 1.0,
                                "price_unit": 100.0,
                                "recurring_invoice": True,
                                "tax_ids": [Command.clear()],
                            }
                        )
                    ],
                }
            )
        )
        order.action_confirm()
        order.order_line.flush_recordset()
        Report = (
            self.env["sale.subscription.report"]
            .sudo()
            .with_context(allowed_company_ids=[usd_cmp.id, eur_cmp.id], company_id=usd_cmp.id)
        )
        lines = Report.search([("order_reference", "=", f"sale.order,{order.id}")])
        self.assertTrue(lines)
        self.assertAlmostEqual(sum(lines.mapped("recurring_monthly")), 50.0, places=2)
        self.assertAlmostEqual(sum(lines.mapped("recurring_total")), 50.0, places=2)

    # R41
    def test_r41_kanban_subscription_state_field_readonly(self):
        view = self.env.ref("sale_subscription.sale_subscription_view_kanban")
        arch = view.arch_db
        self.assertIn('name="subscription_state"', arch)
        self.assertIn('invisible="1"', arch)
        self.assertIn('readonly="1"', arch)
        self.assertNotIn("o_kanban_record_subscription_state", arch)

    # R42
    def test_r42_unsaved_template_toggle_and_sold_lines_revert(self):
        unsaved = self.env["product.template"].new(
            {"name": "Unsaved Recurring Toggle", "type": "service", "recurring_invoice": True}
        )
        unsaved.recurring_invoice = False
        unsaved._onchange_recurring_invoice_type()
        unsaved.recurring_invoice = True
        res = unsaved._onchange_recurring_invoice_type()
        self.assertFalse(res)
        # Saved template with confirmed sale order line reverts flag with warning.
        tmpl = self.env["product.template"].create(
            {"name": "Sold Template", "type": "service", "recurring_invoice": True}
        )
        variant = tmpl.product_variant_id
        order = self.env["sale.order"].create(
            {
                "partner_id": self.partner.id,
                "order_line": [Command.create({"product_id": variant.id, "product_uom_qty": 1.0})],
            }
        )
        order.action_confirm()
        with Form(tmpl) as form:
            form.recurring_invoice = False
        self.assertTrue(tmpl.recurring_invoice)
        # Empty recordset write returns without querying.
        self.env["product.template"].write({})

    # R43 (satisfied through Subs-A button_draft / R29.2)
    def test_r43_unpost_resets_next_invoice_date(self):
        sub = self._create_sub()
        sub.action_confirm()
        sub.write({"next_invoice_date": date(2026, 1, 1)})
        inv = sub._create_invoices()
        inv.action_post()
        self.assertEqual(sub.next_invoice_date, date(2026, 2, 1))
        inv.button_draft()
        self.assertEqual(sub.next_invoice_date, date(2026, 1, 1))
        inv.action_post()
        self.assertEqual(sub.next_invoice_date, date(2026, 2, 1))
        inv.button_draft()
        self.assertEqual(sub.next_invoice_date, date(2026, 1, 1))

    # R36/R37 helpers
    def _demo_provider(self):
        provider = (
            self.env["payment.provider"]
            .sudo()
            .search([("company_id", "=", self.env.company.id)], limit=1)
        )
        if not provider:
            provider = (
                self.env["payment.provider"]
                .sudo()
                .create({"name": "R36 Provider", "code": "none", "is_published": True})
            )
        provider.write({"is_published": True})
        method = (
            self.env["payment.method"].sudo().search([("provider_id", "=", provider.id)], limit=1)
        )
        if not method:
            method = (
                self.env["payment.method"]
                .sudo()
                .create(
                    {
                        "name": "R36 Method",
                        "code": "none",
                        "provider_id": provider.id,
                        "support_tokenization": True,
                    }
                )
            )
        return provider, method

    def _token(self, partner, simulated_state="done"):
        provider, method = self._demo_provider()
        return (
            self.env["payment.token"]
            .sudo()
            .create(
                {
                    "provider_id": provider.id,
                    "payment_method_id": method.id,
                    "payment_details": "4242",
                    "partner_id": partner.id,
                    "provider_ref": f"R36-{partner.id}",
                }
            )
        )

    def test_r36_1_free_contract_no_invoiceable_lines_advances_dates(self):
        sub = self._create_sub()
        sub.action_confirm()
        sub.order_line.write({"product_uom_qty": 0.0})
        sub.write({"next_invoice_date": date(2026, 1, 1)})
        moves = sub._create_recurring_invoice(automatic=True)
        self.assertFalse(moves)
        self.assertEqual(sub.last_invoice_date, date(2026, 1, 1))
        self.assertEqual(sub.next_invoice_date, date(2026, 2, 1))
        self.assertFalse(sub.payment_exception)

    def test_r36_2_exception_reset_branches(self):
        # Failure with draft invoice and no pending tx keeps flag and draft.
        sub = self._create_sub()
        sub.action_confirm()
        sub.write({"next_invoice_date": date(2026, 1, 1)})
        token = self._token(self.partner, simulated_state="error")
        sub.write({"payment_token_id": token.id, "payment_exception": True})
        with patch(
            "odoo.addons.payment.models.payment_transaction.PaymentTransaction._charge_with_token",
            autospec=True,
            side_effect=lambda tx: tx.with_context(payment_safe_write=True)._set_error("refused"),
        ):
            sub._create_recurring_invoice(automatic=True)
        self.assertTrue(sub.payment_exception)
        self.assertTrue(
            sub.invoice_ids.filtered(lambda m: m.state == "draft"),
            "draft invoice must remain in draft on failed payment",
        )
        # Same scenario with pending transaction clears the exception while draft remains.
        sub2 = self._create_sub()
        sub2.action_confirm()
        sub2.write({"next_invoice_date": date(2026, 1, 1), "payment_exception": True})
        sub2.pending_transaction = True
        with patch.object(type(sub2), "_notify_recurring_payment_error"):
            sub2._create_recurring_invoice(automatic=True)
        self.assertFalse(sub2.payment_exception)

    def test_r36_3_token_partner_without_country_goes_through(self):
        partner = self.env["res.partner"].create(
            {"name": "No Country Partner", "email": "nocountry@example.test", "country_id": False}
        )
        sub = self._create_sub()
        sub.partner_id = partner
        sub.action_confirm()
        sub.write({"next_invoice_date": date(2026, 1, 1)})
        token = self._token(partner, simulated_state="done")
        sub.write({"payment_token_id": token.id})
        with patch(
            "odoo.addons.payment.models.payment_transaction.PaymentTransaction._charge_with_token",
            autospec=True,
            side_effect=lambda tx: tx.with_context(payment_safe_write=True)._set_done(),
        ):
            sub._create_recurring_invoice(automatic=True)
        self.assertTrue(sub.transaction_ids)
        self.assertFalse(sub.payment_exception)
        self.assertFalse(sub.pending_transaction)

    def test_r37_refused_then_raised_payment_flow(self):
        sub = self._create_sub()
        sub.action_confirm()
        sub.write({"next_invoice_date": date(2026, 1, 1)})
        token = self._token(self.partner, simulated_state="error")
        sub.write({"payment_token_id": token.id})
        called = {}

        def fake_charge(tx):
            tx.with_context(payment_safe_write=True)._set_error("refused")
            called["tx"] = tx
            raise RuntimeError("network failure after refusal")

        with (
            patch(
                "odoo.addons.payment.models.payment_transaction.PaymentTransaction._charge_with_token",
                autospec=True,
                side_effect=lambda tx: fake_charge(tx),
            ),
            patch.object(type(self.env["ir.cron"]), "_rollback_progress", lambda self: None),
        ):
            sub._create_recurring_invoice(automatic=True)
        self.assertFalse(sub.payment_exception)
        self.assertTrue(sub.pending_transaction)
        draft = sub.invoice_ids.filtered(lambda m: m.state == "draft")
        self.assertTrue(draft, "draft invoice must remain after refused-then-raised payment")
        reference = called["tx"].reference
        mail = self.env["mail.mail"].sudo().search([("subject", "ilike", reference)], limit=1)
        self.assertTrue(mail, "error mail with reference-based subject expected")

    # R40
    def test_r40_payment_form_requires_document_token(self):
        from ..controllers.portal import SubscriptionCustomerPortal

        sub = self._create_sub()
        sub.action_confirm()
        inv = sub._create_invoices()
        inv.action_post()
        controller = SubscriptionCustomerPortal()
        public_env = self.env(user=self.env.ref("base.public_user"))
        with MockRequest(public_env):
            form = controller._get_extra_payment_form_values(
                sale_order_id=sub.id,
                access_token=sub._portal_ensure_token(),
                partner_id=self.partner.id,
                amount=100.0,
                currency_id=sub.currency_id.id,
            )
            self.assertTrue(form.get("is_subscription"))
            with self.assertRaises(AccessError):
                controller._get_extra_payment_form_values(
                    sale_order_id=sub.id,
                    access_token="payment-only-token",
                    partner_id=self.partner.id,
                    amount=100.0,
                    currency_id=sub.currency_id.id,
                )
            inv_form = controller._get_extra_payment_form_values(
                invoice_id=inv.id,
                access_token=inv._portal_ensure_token(),
                partner_id=self.partner.id,
                amount=100.0,
                currency_id=inv.currency_id.id,
            )
            self.assertTrue(inv_form.get("is_subscription"))
            self.assertEqual(inv_form.get("invoice_access_token"), inv._portal_ensure_token())
            with self.assertRaises(AccessError):
                controller._get_extra_payment_form_values(
                    invoice_id=inv.id,
                    access_token="payment-only-token",
                    partner_id=self.partner.id,
                    amount=100.0,
                    currency_id=inv.currency_id.id,
                )

    # R44
    def test_r44_demo_orders_confirmed_and_pricelist_items_empty(self):
        enterprise = self.env.ref(
            "sale_subscription.sub_demo_active_enterprise", raise_if_not_found=False
        )
        if not enterprise:
            self.skipTest("demo data not installed")
        self.assertEqual(enterprise.state, "sale")
        self.assertEqual(enterprise.subscription_state, "3_progress")
        paused = self.env.ref("sale_subscription.sub_demo_paused")
        self.assertEqual(paused.state, "sale")
        self.assertEqual(paused.subscription_state, "4_paused")
        churned = self.env.ref("sale_subscription.sub_demo_churned")
        self.assertEqual(churned.state, "sale")
        self.assertEqual(churned.subscription_state, "6_churn")
        for xmlid in (
            "sale_subscription.demo_rule_office_monthly",
            "sale_subscription.demo_rule_fleet_monthly",
            "sale_subscription.demo_rule_cloud_monthly",
            "sale_subscription.demo_rule_cloud_yearly",
        ):
            item = self.env.ref(xmlid)
            self.assertFalse(item.pricelist_id)
