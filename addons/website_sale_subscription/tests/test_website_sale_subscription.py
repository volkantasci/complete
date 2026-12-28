# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.exceptions import UserError
from odoo.tests.common import HttpCase, tagged

from ..models.product_template import _coerce_plan_id


@tagged("post_install", "-at_install")
class TestWebsiteSaleSubscription(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env["website"].search([], limit=1)
        cls.website.write({"domain": ""})
        cls.second_website = cls.env["website"].create({"name": "Secondary Portal Site"})
        cls.plan_monthly = cls.env.ref("sale_subscription.plan_monthly")
        cls.plan_yearly = cls.env.ref("sale_subscription.plan_yearly")
        cls.plan_quarterly = cls.env["sale.subscription.plan"].create(
            {
                "name": "Quarterly",
                "sequence": 15,
                "billing_period_value": 3,
                "billing_period_unit": "month",
            }
        )
        cls.service_sub = cls.env["product.template"].create(
            {
                "name": "Workspace Suite",
                "type": "service",
                "sale_ok": True,
                "recurring_invoice": True,
                "list_price": 49.0,
                "website_published": True,
                "taxes_id": [Command.clear()],
            }
        )
        cls.env["product.pricelist.item"].create(
            [
                {
                    "pricelist_id": False,
                    "applied_on": "1_product",
                    "product_tmpl_id": cls.service_sub.id,
                    "plan_id": cls.plan_monthly.id,
                    "compute_price": "fixed",
                    "fixed_price": 49.0,
                },
                {
                    "pricelist_id": False,
                    "applied_on": "1_product",
                    "product_tmpl_id": cls.service_sub.id,
                    "plan_id": cls.plan_yearly.id,
                    "compute_price": "fixed",
                    "fixed_price": 490.0,
                },
            ]
        )
        cls.coffee_sub = cls.env["product.template"].create(
            {
                "name": "Roasted Beans Pack",
                "type": "consu",
                "sale_ok": True,
                "recurring_invoice": True,
                "allow_one_time_sale": True,
                "list_price": 28.0,
                "website_published": True,
                "taxes_id": [Command.clear()],
            }
        )
        cls.env["product.pricelist.item"].create(
            [
                {
                    "pricelist_id": False,
                    "applied_on": "1_product",
                    "product_tmpl_id": cls.coffee_sub.id,
                    "plan_id": cls.plan_monthly.id,
                    "compute_price": "fixed",
                    "fixed_price": 24.0,
                },
                {
                    "pricelist_id": False,
                    "applied_on": "1_product",
                    "product_tmpl_id": cls.coffee_sub.id,
                    "plan_id": cls.plan_yearly.id,
                    "compute_price": "fixed",
                    "fixed_price": 240.0,
                },
            ]
        )
        cls.quarterly_sub = cls.env["product.template"].create(
            {
                "name": "Quarterly Advisory",
                "type": "service",
                "sale_ok": True,
                "recurring_invoice": True,
                "list_price": 300.0,
                "website_published": True,
                "taxes_id": [Command.clear()],
            }
        )
        cls.env["product.pricelist.item"].create(
            {
                "pricelist_id": False,
                "applied_on": "1_product",
                "product_tmpl_id": cls.quarterly_sub.id,
                "plan_id": cls.plan_quarterly.id,
                "compute_price": "fixed",
                "fixed_price": 300.0,
            }
        )
        cls.partner = cls.env["res.partner"].create({"name": "Subscriber Test"})

    def test_plan_phrases_normalization_and_savings_badges(self):
        self.assertEqual(self.plan_monthly.billing_period_display_sentence, "per month")
        self.assertEqual(self.plan_monthly.delivery_period_display, "Deliver every month")
        self.assertEqual(self.plan_quarterly.billing_period_display_sentence, "per 3 months")
        self.assertEqual(self.plan_quarterly.delivery_period_display, "Deliver every 3 months")

        svc_info = self.make_jsonrpc_request(
            "/website_sale/get_combination_info",
            {
                "product_template_id": self.service_sub.id,
                "product_id": self.service_sub.product_variant_id.id,
                "combination": [],
                "add_qty": 1,
            },
        )
        self.assertTrue(svc_info["is_subscription"])
        self.assertTrue(svc_info["is_plan_possible"])
        by_plan = {row["plan_id"]: row for row in svc_info["pricings"]}
        self.assertAlmostEqual(
            by_plan[self.plan_monthly.id]["to_minimum_billing_period"], 49.0, places=2
        )
        self.assertEqual(by_plan[self.plan_monthly.id]["discounted_price"], 0)
        self.assertAlmostEqual(
            by_plan[self.plan_yearly.id]["to_minimum_billing_period"], 40.83, places=2
        )
        self.assertEqual(by_plan[self.plan_yearly.id]["discounted_price"], 16)

        coffee_info = self.make_jsonrpc_request(
            "/website_sale/get_combination_info",
            {
                "product_template_id": self.coffee_sub.id,
                "product_id": self.coffee_sub.product_variant_id.id,
                "combination": [],
                "add_qty": 1,
            },
        )
        self.assertTrue(coffee_info["allow_one_time_sale"])
        self.assertNotIn("subscription_default_pricing_plan_id", coffee_info)
        coffee_rows = {row["plan_id"]: row for row in coffee_info["pricings"]}
        self.assertEqual(coffee_rows[self.plan_monthly.id]["table_name"], "Deliver every month")
        self.assertEqual(coffee_rows[self.plan_yearly.id]["table_name"], "Deliver every year")
        self.assertEqual(coffee_rows[self.plan_monthly.id]["discounted_price"], 14)

    def test_single_plan_cart_lock_one_time_isolation_and_optional_constraint(self):
        cart = self.env["sale.order"].create(
            {"partner_id": self.partner.id, "website_id": self.website.id}
        )
        cart._cart_add(
            product_id=self.service_sub.product_variant_id.id,
            quantity=1,
            plan_id=self.plan_monthly.id,
        )
        self.assertEqual(cart.plan_id, self.plan_monthly)
        self.assertAlmostEqual(cart.amount_untaxed, 49.0, places=2)

        with self.assertRaises(UserError):
            cart._cart_add(
                product_id=self.quarterly_sub.product_variant_id.id,
                quantity=1,
                plan_id=self.plan_quarterly.id,
            )

        self.assertFalse(cart.order_line[0]._is_reorder_allowed())
        cart.order_line.unlink()
        cart.with_context(skip_recheck=False)._verify_cart_after_update()
        self.assertFalse(cart.plan_id)

        # Buy Once isolation blocks recurring-only items
        cart._cart_add(product_id=self.coffee_sub.product_variant_id.id, quantity=1, plan_id=False)
        self.assertTrue(cart._has_one_time_sale())
        self.assertAlmostEqual(cart.amount_untaxed, 28.0, places=2)
        with self.assertRaises(UserError):
            cart._cart_add(
                product_id=self.service_sub.product_variant_id.id,
                quantity=1,
                plan_id=self.plan_monthly.id,
            )

        # Configurator exposes locked_plan_id via HTTP session
        self.make_jsonrpc_request(
            "/shop/cart/add",
            {
                "product_template_id": self.service_sub.id,
                "product_id": self.service_sub.product_variant_id.id,
                "quantity": 1,
                "plan_id": self.plan_monthly.id,
            },
        )
        cfg = self.make_jsonrpc_request(
            "/website_sale/product_configurator/get_values",
            {
                "product_template_id": self.service_sub.id,
                "quantity": 1,
                "so_date": "2026-12-20T09:00:00Z",
            },
        )
        self.assertEqual(cfg.get("locked_plan_id"), self.plan_monthly.id)

        with self.assertRaises(UserError):
            self.service_sub.write({"optional_product_ids": [Command.link(self.quarterly_sub.id)]})

    def test_recurring_donation_fpos_recompute_portal_site_and_lists(self):
        donation_info = self.make_jsonrpc_request("/shop/donation/info", {})
        rec_tmpl = self.env.ref("website_sale_subscription.product_recurring_donation")
        self.assertFalse(rec_tmpl.website_published)
        self.assertEqual(donation_info.get("recurring_product_template_id"), rec_tmpl.id)
        plan_names = {p["name"] for p in donation_info.get("plans", [])}
        self.assertTrue({"Monthly", "Yearly"}.issubset(plan_names))

        country_a = self.env.ref("base.us")
        country_b = self.env.ref("base.fr")
        tax_std = self.env["account.tax"].create(
            {"name": "Sub Std 10%", "amount": 10.0, "type_tax_use": "sale"}
        )
        fpos_b = self.env["account.fiscal.position"].create(
            {
                "name": "FR Auto FPos",
                "auto_apply": True,
                "country_id": country_b.id,
            }
        )
        tax_alt = self.env["account.tax"].create(
            {
                "name": "Sub Alt 20%",
                "amount": 20.0,
                "type_tax_use": "sale",
                "fiscal_position_ids": [Command.set([fpos_b.id])],
                "original_tax_ids": [Command.set([tax_std.id])],
            }
        )
        taxed_sub = self.env["product.template"].create(
            {
                "name": "Taxed Workspace Plan",
                "type": "service",
                "sale_ok": True,
                "recurring_invoice": True,
                "list_price": 49.0,
                "taxes_id": [Command.set([tax_std.id])],
            }
        )
        customer = self.env["res.partner"].create(
            {"name": "FPos Customer", "country_id": country_a.id}
        )
        sub = self.env["sale.order"].create(
            {
                "partner_id": customer.id,
                "website_id": self.second_website.id,
                "plan_id": self.plan_monthly.id,
                "is_subscription": True,
                "order_line": [
                    Command.create(
                        {
                            "product_id": taxed_sub.product_variant_id.id,
                            "product_uom_qty": 1.0,
                            "price_unit": 49.0,
                            "tax_ids": [Command.set([tax_std.id])],
                            "recurring_invoice": True,
                        }
                    )
                ],
            }
        )
        sub.action_confirm()
        sub.write({"subscription_state": "6_churn"})
        customer.write({"country_id": country_b.id})
        self.assertNotEqual(sub.fiscal_position_id, fpos_b)
        sub.set_open()
        self.assertEqual(sub.fiscal_position_id, fpos_b)
        self.assertEqual(sub.order_line.tax_ids, tax_alt)

        # Active website subscription included in partner recompute domain
        sub.write({"fiscal_position_id": False})
        customer.write({"zip": "75001"})
        self.assertEqual(sub.fiscal_position_id, fpos_b)

        # Portal subscription URL switches to order assigned website
        token = sub._portal_ensure_token()
        resp = self.url_open(f"/my/subscriptions/{sub.id}?access_token={token}")
        self.assertEqual(resp.status_code, 200)

        # Backend list columns load cleanly
        sub_list_id = self.env.ref("sale_subscription.sale_subscription_view_list").id
        sub_arch = self.env["sale.order"].get_view(view_id=sub_list_id, view_type="list")["arch"]
        self.assertIn('name="website_id"', sub_arch)

        ecom_list_id = self.env.ref("website_sale.sale_order_list_view_ecommerce").id
        ecom_arch = self.env["sale.order"].get_view(view_id=ecom_list_id, view_type="list")["arch"]
        for fname in ("subscription_state", "recurring_total", "plan_id", "recurring_monthly"):
            self.assertIn(f'name="{fname}"', ecom_arch)

    def test_consumable_max_price_formula_discount_and_locked_shop(self):
        self.assertEqual(_coerce_plan_id(None), 0)
        self.assertEqual(_coerce_plan_id("invalid"), 0)
        self.assertEqual(_coerce_plan_id(str(self.plan_monthly.id)), self.plan_monthly.id)
        self.assertEqual(_coerce_plan_id(self.plan_yearly), self.plan_yearly.id)

        consu_sub_only = self.env["product.template"].create(
            {
                "name": "Tea Refill Crate",
                "type": "consu",
                "sale_ok": True,
                "recurring_invoice": True,
                "allow_one_time_sale": False,
                "list_price": 40.0,
                "website_published": True,
                "taxes_id": [Command.clear()],
            }
        )
        self.env["product.pricelist.item"].create(
            [
                {
                    "pricelist_id": False,
                    "applied_on": "1_product",
                    "product_tmpl_id": consu_sub_only.id,
                    "plan_id": self.plan_monthly.id,
                    "compute_price": "fixed",
                    "fixed_price": 40.0,
                },
                {
                    "pricelist_id": False,
                    "applied_on": "1_product",
                    "product_tmpl_id": consu_sub_only.id,
                    "plan_id": self.plan_yearly.id,
                    "compute_price": "fixed",
                    "fixed_price": 30.0,
                },
            ]
        )
        consu_info = self.make_jsonrpc_request(
            "/website_sale/get_combination_info",
            {
                "product_template_id": consu_sub_only.id,
                "product_id": consu_sub_only.product_variant_id.id,
                "combination": [],
                "add_qty": 1,
            },
        )
        consu_rows = {row["plan_id"]: row for row in consu_info["pricings"]}
        self.assertFalse(consu_info["allow_one_time_sale"])
        self.assertEqual(consu_rows[self.plan_yearly.id]["discounted_price"], 25)
        self.assertEqual(consu_rows[self.plan_monthly.id]["discounted_price"], 0)

        promo_sub = self.env["product.template"].create(
            {
                "name": "Promo Cloud Node",
                "type": "service",
                "sale_ok": True,
                "recurring_invoice": True,
                "list_price": 100.0,
                "website_published": True,
                "taxes_id": [Command.clear()],
            }
        )
        self.env["product.pricelist.item"].create(
            {
                "pricelist_id": False,
                "applied_on": "1_product",
                "product_tmpl_id": promo_sub.id,
                "plan_id": self.plan_monthly.id,
                "compute_price": "discount",
                "base": "list_price",
                "price_discount": 20.0,
            }
        )
        promo_info = self.make_jsonrpc_request(
            "/website_sale/get_combination_info",
            {
                "product_template_id": promo_sub.id,
                "product_id": promo_sub.product_variant_id.id,
                "combination": [],
                "add_qty": 1,
            },
        )
        self.assertEqual(len(promo_info["pricings"]), 1)
        self.assertAlmostEqual(promo_info["pricings"][0]["price"], 80.0, places=2)
        self.assertEqual(promo_info["pricings"][0]["discounted_price"], 20)

        single_resp = self.url_open(f"/shop/{self.quarterly_sub.id}")
        self.assertEqual(single_resp.status_code, 200)
        self.assertIn("o_sub_single_plan_heading", single_resp.text)

        self.make_jsonrpc_request(
            "/shop/cart/add",
            {
                "product_template_id": self.service_sub.id,
                "product_id": self.service_sub.product_variant_id.id,
                "quantity": 1,
                "plan_id": self.plan_monthly.id,
            },
        )
        shop_resp = self.url_open("/shop")
        self.assertEqual(shop_resp.status_code, 200)
        incompat_resp = self.url_open(f"/shop/{self.quarterly_sub.id}")
        self.assertEqual(incompat_resp.status_code, 200)
        self.assertIn("o_sub_incompatible_alert", incompat_resp.text)

        rec_tmpl = self.env.ref("website_sale_subscription.product_recurring_donation")
        donation_order = self.env["sale.order"].create(
            {"partner_id": self.partner.id, "website_id": self.website.id}
        )
        donation_line = self.env["sale.order.line"].create(
            {
                "order_id": donation_order.id,
                "product_id": rec_tmpl.product_variant_id.id,
                "product_uom_qty": 1.0,
                "price_unit": 25.0,
            }
        )
        self.assertAlmostEqual(donation_line._get_pricelist_price(), 25.0, places=2)

    def test_a39_recurring_donation_helper_idempotent_and_company_skip(self):
        """A39: helper creates data-keyed rules, is idempotent and skips company plans."""
        Donation = self.env["product.template"]
        donation_tmpl = self.env.ref("website_sale_subscription.product_recurring_donation")
        module_data = self.env["ir.model.data"].sudo()
        Item = self.env["product.pricelist.item"].sudo()
        names = (
            "product_recurring_donation_pricing_monthly",
            "product_recurring_donation_pricing_yearly",
        )

        def _clear_rules():
            records = module_data.search(
                [("module", "=", "website_sale_subscription"), ("name", "in", list(names))]
            )
            items = Item.browse(records.mapped("res_id")).exists()
            records.unlink()
            items.unlink()
            Item.search(
                [
                    ("product_tmpl_id", "=", donation_tmpl.id),
                    ("plan_id", "in", [self.plan_monthly.id, self.plan_yearly.id]),
                ]
            ).unlink()

        _clear_rules()
        Donation._ensure_recurring_donation_pricings()
        for name, plan in (
            ("product_recurring_donation_pricing_monthly", self.plan_monthly),
            ("product_recurring_donation_pricing_yearly", self.plan_yearly),
        ):
            md = module_data.search(
                [("module", "=", "website_sale_subscription"), ("name", "=", name)], limit=1
            )
            self.assertTrue(md, f"Missing data key {name}")
            self.assertTrue(md.noupdate)
            item = Item.browse(md.res_id)
            self.assertEqual(item.product_tmpl_id, donation_tmpl)
            self.assertEqual(item.plan_id, plan)
            self.assertFalse(item.pricelist_id)
            self.assertEqual(item.applied_on, "1_product")
            self.assertEqual(item.compute_price, "fixed")
            self.assertAlmostEqual(item.fixed_price, 1.0, places=2)

        rules_count = Item.search_count(
            [
                ("product_tmpl_id", "=", donation_tmpl.id),
                ("plan_id", "in", [self.plan_monthly.id, self.plan_yearly.id]),
            ]
        )
        self.assertEqual(rules_count, 2)
        Donation._ensure_recurring_donation_pricings()
        self.assertEqual(
            Item.search_count(
                [
                    ("product_tmpl_id", "=", donation_tmpl.id),
                    ("plan_id", "in", [self.plan_monthly.id, self.plan_yearly.id]),
                ]
            ),
            rules_count,
        )

        # A company-bound monthly plan is skipped while the yearly rule is created.
        _clear_rules()
        self.plan_monthly.write({"company_id": self.env.company.id})
        Donation._ensure_recurring_donation_pricings()
        self.assertFalse(
            module_data.search(
                [
                    ("module", "=", "website_sale_subscription"),
                    ("name", "=", "product_recurring_donation_pricing_monthly"),
                ],
                limit=1,
            )
        )
        self.assertFalse(
            Item.search_count(
                [
                    ("product_tmpl_id", "=", donation_tmpl.id),
                    ("plan_id", "=", self.plan_monthly.id),
                ]
            )
        )
        self.assertTrue(
            module_data.search(
                [
                    ("module", "=", "website_sale_subscription"),
                    ("name", "=", "product_recurring_donation_pricing_yearly"),
                ],
                limit=1,
            )
        )
        yearly_rule = Item.search(
            [
                ("product_tmpl_id", "=", donation_tmpl.id),
                ("plan_id", "=", self.plan_yearly.id),
            ]
        )
        self.assertEqual(len(yearly_rule), 1)
        Donation._ensure_recurring_donation_pricings()
        self.assertEqual(
            Item.search_count(
                [
                    ("product_tmpl_id", "=", donation_tmpl.id),
                    ("plan_id", "=", self.plan_yearly.id),
                ]
            ),
            1,
        )

    def test_a40_daily_plan_table_and_one_time_template_compile(self):
        """A40: a daily plan normalizes with 365 days/year; one-time template compiles cleanly."""
        daily_plan = self.env["sale.subscription.plan"].create(
            {
                "name": "Daily Advisory Plan",
                "billing_period_value": 1,
                "billing_period_unit": "month",
            }
        )
        self.env.cr.execute(
            "UPDATE sale_subscription_plan SET billing_period_unit = 'day' WHERE id = %s",
            (daily_plan.id,),
        )
        daily_plan.invalidate_recordset(["billing_period_unit"])
        weekly_plan = self.env["sale.subscription.plan"].create(
            {
                "name": "Weekly Advisory Plan",
                "billing_period_value": 1,
                "billing_period_unit": "week",
            }
        )
        product = self.env["product.template"].create(
            {
                "name": "Daily Advisory Retainer",
                "type": "service",
                "sale_ok": True,
                "recurring_invoice": True,
                "list_price": 10.0,
                "website_published": True,
                "taxes_id": [Command.clear()],
            }
        )
        self.env["product.pricelist.item"].create(
            [
                {
                    "pricelist_id": False,
                    "applied_on": "1_product",
                    "product_tmpl_id": product.id,
                    "plan_id": daily_plan.id,
                    "compute_price": "fixed",
                    "fixed_price": 10.0,
                },
                {
                    "pricelist_id": False,
                    "applied_on": "1_product",
                    "product_tmpl_id": product.id,
                    "plan_id": weekly_plan.id,
                    "compute_price": "fixed",
                    "fixed_price": 50.0,
                },
            ]
        )
        info = self.make_jsonrpc_request(
            "/website_sale/get_combination_info",
            {
                "product_template_id": product.id,
                "product_id": product.product_variant_id.id,
                "combination": [],
                "add_qty": 1,
            },
        )
        rows = {row["plan_id"]: row for row in info["pricings"]}
        daily_row = rows[daily_plan.id]
        weekly_row = rows[weekly_plan.id]
        self.assertEqual(daily_row["minimum_billing_unit"], "day")
        self.assertAlmostEqual(daily_row["to_minimum_billing_period"], 10.0, places=2)
        self.assertIn("/ day", daily_row["formatted_minimum_rate"])
        self.assertEqual(daily_row["discounted_price"], 0)
        # 50 per week normalized to the daily cycle: 50 * 52 / 365 = 7.123...
        self.assertAlmostEqual(weekly_row["to_minimum_billing_period"], 7.12, places=2)
        self.assertIn("/ day", weekly_row["formatted_minimum_rate"])
        self.assertGreaterEqual(weekly_row["discounted_price"], 28)

        with self.assertNoLogs("odoo.addons.base.models.ir_qweb", level="WARNING"):
            html = self.env["ir.qweb"]._render(
                "website_sale_subscription.subscription_one_time_sale",
                {
                    "combination_info": {
                        "original_list_price": 28.0,
                        "formatted_original_list_price": "$ 28.00",
                    },
                    "active_plan_id": 0,
                },
            )
        self.assertIn("Buy Once", str(html))
        self.assertIn("28.00", str(html))
