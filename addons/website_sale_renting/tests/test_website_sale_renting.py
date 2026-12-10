# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, timedelta

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests.common import HttpCase, tagged


def _next_monday_date():
    today = fields.Date.today()
    days_ahead = (7 - today.weekday()) % 7 or 7
    return today + timedelta(days=days_ahead)


@tagged("post_install", "-at_install")
class TestWebsiteSaleRenting(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env["website"].search([], limit=1)
        cls.website.write({"domain": "", "tz": "UTC"})
        cls.company = cls.website.company_id or cls.env.company
        attendances = [
            Command.create(
                {
                    "dayofweek": str(dow),
                    "hour_from": 9.0,
                    "hour_to": 18.0,
                }
            )
            for dow in range(5)
        ]
        cls.calendar = cls.env["resource.calendar"].create(
            {
                "name": "Rental Test Weekdays",
                "company_id": cls.company.id,
                "attendance_ids": attendances,
            }
        )
        cls.company.rental_resource_calendar_id = cls.calendar
        cls.cam = cls.env["product.template"].create(
            {
                "name": "Field Cinema Camera",
                "type": "consu",
                "list_price": 120.0,
                "rent_periodicity": "days",
                "pickup_time": 9.0,
                "return_time": 18.0,
                "website_published": True,
                "sale_ok": True,
                "taxes_id": [Command.clear()],
            }
        )
        cls.rig = cls.env["product.template"].create(
            {
                "name": "Studio Lighting Set",
                "type": "consu",
                "list_price": 65.0,
                "rent_periodicity": "days",
                "pickup_time": 9.0,
                "return_time": 18.0,
                "website_published": True,
                "sale_ok": True,
                "taxes_id": [Command.clear()],
            }
        )
        cls.booth = cls.env["product.template"].create(
            {
                "name": "Hourly Audio Suite",
                "type": "service",
                "list_price": 35.0,
                "rent_periodicity": "hours",
                "website_published": True,
                "sale_ok": True,
                "taxes_id": [Command.clear()],
            }
        )
        cls.regular = cls.env["product.template"].create(
            {
                "name": "Standard Lens Cloth",
                "type": "consu",
                "list_price": 12.0,
                "website_published": True,
                "sale_ok": True,
                "taxes_id": [Command.clear()],
            }
        )
        cls.min_rental = cls.env["product.template"].create(
            {
                "name": "Minimum Four Day Crane",
                "type": "consu",
                "list_price": 200.0,
                "rent_periodicity": "days",
                "pickup_time": 9.0,
                "return_time": 18.0,
                "minimum_quantity": 4,
                "website_published": True,
                "sale_ok": True,
                "taxes_id": [Command.clear()],
            }
        )
        cls.partner = cls.env["res.partner"].create({"name": "Rental Shopper"})

    def test_auto_install_and_deferred_boundary(self):
        Module = self.env["ir.module.module"].sudo()
        for name in (
            "website_sale_renting",
            "website_sale_subscription",
            "event_enterprise",
            "event_social",
        ):
            rec = Module.search([("name", "=", name)], limit=1)
            self.assertTrue(rec, f"Missing {name}")
            self.assertEqual(rec.state, "installed", f"Expected {name} installed")
        deferred = (
            "website_appointment",
            "website_appointment_account_payment",
            "website_appointment_crm",
            "website_appointment_sale",
            "website_appointment_sale_project",
            "website_sale_stock_renting",
            "website_sale_collect_renting",
            "website_sale_renting_planning",
            "website_sale_enterprise",
            "website_event_social",
            "website_event_track_social",
        )
        installed_deferred = Module.search([("name", "in", deferred), ("state", "=", "installed")])
        self.assertFalse(installed_deferred.mapped("name"))

    def test_timezone_settings_and_non_hourly_clock_snap(self):
        cfg = (
            self.env["res.config.settings"]
            .with_context(website_id=self.website.id)
            .create({"website_id": self.website.id, "tz": "America/New_York"})
        )
        cfg.execute()
        self.assertEqual(self.website.tz, "America/New_York")
        self.assertIn("UTC", self.website._get_utc_offset())

        mon = _next_monday_date()
        thu = mon + timedelta(days=3)
        cart = self.env["sale.order"].create(
            {"partner_id": self.partner.id, "website_id": self.website.id}
        )
        cart._cart_add(
            product_id=self.cam.product_variant_id.id,
            quantity=1,
            start_date=f"{mon.isoformat()} 15:00:00",
            end_date=f"{thu.isoformat()} 16:00:00",
        )
        loc_start = cart._to_order_tz(cart.rental_start_date)
        loc_end = cart._to_order_tz(cart.rental_return_date)
        self.assertEqual((loc_start.hour, loc_start.minute), (9, 0))
        self.assertEqual((loc_end.hour, loc_end.minute), (18, 0))

    def test_shop_filter_pricing_toggle_and_min_qty_default(self):
        mon = _next_monday_date()
        thu = mon + timedelta(days=3)
        start_s = f"{mon.isoformat()} 09:00:00"
        end_s = f"{thu.isoformat()} 18:00:00"

        def_start, def_end = self.min_rental._get_default_rental_dates(tz="UTC")
        self.assertGreaterEqual(self.min_rental._get_number_of_periods(def_start, def_end), 4)

        resp = self.url_open(
            f"/shop?start_date={start_s.replace(' ', '+')}&end_date={end_s.replace(' ', '+')}"
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.text
        self.assertIn("Field Cinema Camera", body)
        self.assertIn("4 Days", body)
        self.assertIn("480.00", body)
        self.assertNotIn("Standard Lens Cloth", body)

        self.env["ir.config_parameter"].sudo().set_str(
            "website_sale_renting.shop_compute_rental_price", "False"
        )
        resp_flat = self.url_open(
            f"/shop?start_date={start_s.replace(' ', '+')}&end_date={end_s.replace(' ', '+')}"
        )
        self.assertEqual(resp_flat.status_code, 200)
        self.assertIn("120.00", resp_flat.text)
        self.env["ir.config_parameter"].sudo().set_str(
            "website_sale_renting.shop_compute_rental_price", "True"
        )

    def test_constraints_rpc_single_period_and_checkout_guards(self):
        mon = _next_monday_date()
        sun = mon + timedelta(days=6)
        payload = self.make_jsonrpc_request(
            "/rental/product/constraints",
            {"min_date": f"{mon.isoformat()} 00:00:00", "max_date": f"{sun.isoformat()} 23:59:59"},
        )
        self.assertTrue(payload["has_rental_calendar"])
        self.assertIn(mon.isoformat(), payload["working_days_and_hours"])
        self.assertNotIn(sun.isoformat(), payload["working_days_and_hours"])
        self.assertEqual(self.make_jsonrpc_request("/rental/product/availabilities", {}), {})

        thu = mon + timedelta(days=3)
        tue = mon + timedelta(days=1)
        fri = mon + timedelta(days=4)
        cart = self.env["sale.order"].create(
            {"partner_id": self.partner.id, "website_id": self.website.id}
        )
        cart._cart_add(
            product_id=self.cam.product_variant_id.id,
            quantity=1,
            start_date=datetime.combine(mon, datetime.min.time()).replace(hour=9),
            end_date=datetime.combine(thu, datetime.min.time()).replace(hour=18),
        )
        with self.assertRaises(UserError):
            cart._cart_add(
                product_id=self.rig.product_variant_id.id,
                quantity=1,
                start_date=datetime.combine(tue, datetime.min.time()).replace(hour=9),
                end_date=datetime.combine(fri, datetime.min.time()).replace(hour=18),
            )

        warn_ok = cart._cart_update_renting_period(
            f"{mon.isoformat()} 09:00:00", f"{fri.isoformat()} 18:00:00"
        )
        self.assertEqual(warn_ok, "")
        self.assertAlmostEqual(cart.amount_untaxed, 600.0, places=2)
        self.assertTrue(cart._is_cart_ready_for_checkout())

        prev_end = cart.rental_return_date
        warn_wknd = cart._cart_update_renting_period(
            f"{mon.isoformat()} 09:00:00", f"{sun.isoformat()} 18:00:00"
        )
        self.assertTrue(warn_wknd)
        self.assertEqual(cart.rental_return_date, prev_end)

        past = fields.Datetime.now() - timedelta(hours=2)
        warn_past = cart._cart_update_renting_period(past, prev_end)
        self.assertTrue(warn_past)
        self.assertEqual(cart.rental_return_date, prev_end)

        cart.with_context(skip_rental_recompute=True).write({"rental_start_date": past})
        self.assertFalse(cart._is_cart_ready_for_checkout())

        cart.order_line.unlink()
        cart._verify_cart_after_update()
        self.assertFalse(cart.rental_start_date)
        self.assertFalse(cart.rental_return_date)

        # Rental orders list view exposes optional website_id when multi-website is enabled
        self.env.user.write(
            {"group_ids": [Command.link(self.env.ref("website.group_multi_website").id)]}
        )
        view_id = self.env.ref("sale_renting.rental_order_view_list").id
        arch = self.env["sale.order"].get_view(view_id=view_id, view_type="list")["arch"]
        self.assertIn('name="website_id"', arch)
