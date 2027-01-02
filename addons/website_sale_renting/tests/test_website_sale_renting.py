# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, timedelta
from unittest.mock import patch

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
        # event_enterprise/event_social auto-install only when event is present (full install).
        event_installed = bool(
            Module.search_count([("name", "=", "event"), ("state", "=", "installed")])
        )
        names = ["website_sale_renting", "website_sale_subscription"]
        if event_installed:
            names += ["event_enterprise", "event_social"]
        for name in names:
            rec = Module.search([("name", "=", name)], limit=1)
            self.assertTrue(rec, f"Missing {name}")
            self.assertEqual(rec.state, "installed", f"Expected {name} installed")
        # website_appointment is now delivered in Complete and auto-installs when
        # appointment + website are installed; it is no longer a deferred bridge.
        appointment_installed = bool(
            Module.search_count([("name", "=", "appointment"), ("state", "=", "installed")])
        )
        if appointment_installed:
            rec = Module.search([("name", "=", "website_appointment")], limit=1)
            self.assertTrue(rec, "Missing website_appointment")
            self.assertEqual(rec.state, "installed", "Expected website_appointment installed")
        # EE-2 delivered website_appointment_crm (with appointment_crm) and
        # website_sale_renting_planning (with planning); they are no longer deferred.
        if appointment_installed and Module.search_count(
            [("name", "=", "appointment_crm"), ("state", "=", "installed")]
        ):
            rec = Module.search([("name", "=", "website_appointment_crm")], limit=1)
            self.assertTrue(rec, "Missing website_appointment_crm")
            self.assertEqual(rec.state, "installed", "Expected website_appointment_crm installed")
        if Module.search_count([("name", "=", "planning"), ("state", "=", "installed")]):
            rec = Module.search([("name", "=", "website_sale_renting_planning")], limit=1)
            self.assertTrue(rec, "Missing website_sale_renting_planning")
            self.assertEqual(
                rec.state, "installed", "Expected website_sale_renting_planning installed"
            )
        deferred = (
            "website_appointment_account_payment",
            "website_appointment_sale",
            "website_appointment_sale_project",
            "website_sale_stock_renting",
            "website_sale_collect_renting",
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

    def test_a36_product_page_default_dates_keep_utc_offset(self):
        """A36: a UTC+1 website at midnight local serializes offset-bearing UTC strings."""
        self.website.write({"tz": "Europe/Paris"})
        always_open = self.env["resource.calendar"].create(
            {
                "name": "Always Open Rental Desk",
                "attendance_ids": [
                    Command.create(
                        {"dayofweek": str(d), "hour_from": 0.0, "hour_to": 24.0}
                    )
                    for d in range(7)
                ],
            }
        )
        self.company.rental_resource_calendar_id = always_open
        tmpl = self.env["product.template"].create(
            {
                "name": "Offset Test Projector",
                "type": "consu",
                "list_price": 50.0,
                "rent_periodicity": "days",
                "pickup_time": 0.0,
                "return_time": 0.0,
                "website_published": True,
                "sale_ok": True,
                "taxes_id": [Command.clear()],
            }
        )
        # Frozen at 2027-01-01 22:00 UTC = 2027-01-01 23:00 local. The default
        # pickup snaps to the next day at midnight local = 2027-01-01 23:00 UTC,
        # i.e. 2 January local; the return is one period later.
        frozen = datetime(2027, 1, 1, 22, 0, 0)
        with patch.object(fields.Datetime, "now", return_value=frozen):
            info = self.make_jsonrpc_request(
                "/website_sale/get_combination_info",
                {
                    "product_template_id": tmpl.id,
                    "product_id": tmpl.product_variant_id.id,
                    "combination": [],
                    "add_qty": 1,
                },
            )
        self.assertEqual(info["default_start_date"], "2027-01-01 23:00:00+00:00")
        self.assertEqual(info["default_end_date"], "2027-01-02 23:00:00+00:00")
        self.assertEqual(info["rental_duration"], 1)

        resp = self.url_open(f"/shop/{tmpl.id}")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("o_website_sale_daterange_picker", resp.text)

    def test_a37_minimum_rental_duration_formula_message_and_picker_data(self):
        """A37: (ceil(min/qty) - 1) periods, max over lines, products named in the error."""
        mon = _next_monday_date()
        cart = self.env["sale.order"].create(
            {"partner_id": self.partner.id, "website_id": self.website.id}
        )
        cart._cart_add(
            product_id=self.min_rental.product_variant_id.id,
            quantity=5,
            start_date=f"{mon.isoformat()} 09:00:00",
            end_date=f"{mon.isoformat()} 18:00:00",
        )
        # min 4, qty 5 -> ceil(4/5) - 1 = 0 extra periods
        self.assertEqual(cart._get_minimum_rental_duration(), 0)
        cart.order_line.write({"product_uom_qty": 2})
        # ceil(4/2) - 1 = 1 day
        self.assertEqual(cart._get_minimum_rental_duration(), 86400)
        cart.order_line.write({"product_uom_qty": 1})
        self.assertEqual(cart._get_minimum_rental_duration(), 3 * 86400)

        # Two products: the maximum duration wins
        min_two = self.env["product.template"].create(
            {
                "name": "Minimum Ten Day Crane",
                "type": "consu",
                "list_price": 100.0,
                "rent_periodicity": "days",
                "pickup_time": 9.0,
                "return_time": 18.0,
                "minimum_quantity": 10,
                "website_published": True,
                "sale_ok": True,
                "taxes_id": [Command.clear()],
            }
        )
        cart2 = self.env["sale.order"].create(
            {"partner_id": self.partner.id, "website_id": self.website.id}
        )
        cart2._cart_add(
            product_id=self.min_rental.product_variant_id.id,
            quantity=2,
            start_date=f"{mon.isoformat()} 09:00:00",
            end_date=f"{mon.isoformat()} 18:00:00",
        )
        cart2._cart_add(
            product_id=min_two.product_variant_id.id,
            quantity=5,
            start_date=f"{mon.isoformat()} 09:00:00",
            end_date=f"{mon.isoformat()} 18:00:00",
        )
        # _cart_add raises quantities to the product minimum; set the lower
        # ordered quantities the R44 formula is about.
        cart2.order_line.filtered(
            lambda ln: ln.product_id == self.min_rental.product_variant_id
        ).write({"product_uom_qty": 2})
        cart2.order_line.filtered(
            lambda ln: ln.product_id == min_two.product_variant_id
        ).write({"product_uom_qty": 5})
        # crane: (ceil(4/2)-1)=1 day; min ten: (ceil(10/5)-1)=1 day -> max 1 day
        self.assertEqual(cart2._get_minimum_rental_duration(), 86400)
        cart2.order_line.filtered(lambda ln: ln.product_id == min_two.product_variant_id).write(
            {"product_uom_qty": 2}
        )
        # min ten qty 2 -> ceil(10/2)-1 = 4 days > crane 1 day
        self.assertEqual(cart2._get_minimum_rental_duration(), 4 * 86400)

        # Single-day cart below minimum is blocked and message names the product
        short_cart = self.env["sale.order"].create(
            {"partner_id": self.partner.id, "website_id": self.website.id}
        )
        short_cart._cart_add(
            product_id=self.min_rental.product_variant_id.id,
            quantity=1,
            start_date=f"{mon.isoformat()} 09:00:00",
            end_date=f"{mon.isoformat()} 18:00:00",
        )
        # _cart_add raises the quantity to the minimum; model a customer who
        # lowers the ordered quantity to one unit for the one-day period.
        short_cart.order_line.write({"product_uom_qty": 1})
        msg = short_cart._get_rental_dates_error_message()
        self.assertIn(self.min_rental.name, msg)
        self.assertIn("too short", msg)
        self.assertIn("ordered quantity", msg)
        self.assertFalse(short_cart._is_cart_ready_for_checkout())

        # Route exposes minimum_rental_duration in seconds for the cart in session
        self.make_jsonrpc_request(
            "/shop/cart/add",
            {
                "product_template_id": min_two.id,
                "product_id": min_two.product_variant_id.id,
                "quantity": 1,
            },
        )
        session_cart = self.env["sale.order"].sudo().search(
            [
                ("website_id", "=", self.website.id),
                ("state", "=", "draft"),
                ("order_line.product_id", "=", min_two.product_variant_id.id),
            ],
            order="id desc",
            limit=1,
        )
        self.assertTrue(session_cart, "Session cart with the minimum-quantity product not found")
        session_cart.order_line.filtered(
            lambda ln: ln.product_id == min_two.product_variant_id
        ).write({"product_uom_qty": 1})
        payload = self.make_jsonrpc_request(
            "/rental/product/constraints",
            {
                "min_date": f"{mon.isoformat()} 00:00:00",
                "max_date": f"{(mon + timedelta(days=6)).isoformat()} 23:59:59",
            },
        )
        self.assertEqual(payload.get("minimum_rental_duration"), 9 * 86400)

    def test_a38_default_end_extends_for_minimum_quantity(self):
        """A38: the default end covers minimum_quantity periods; a shorter pick raises R44."""
        mon = _next_monday_date()
        # The 18:00 return sits on the weekday calendar's closing boundary, so
        # use an always-open desk for this frozen default-date regression.
        always_open = self.env["resource.calendar"].create(
            {
                "name": "Minimum Quantity Rental Desk",
                "attendance_ids": [
                    Command.create({"dayofweek": str(d), "hour_from": 0.0, "hour_to": 24.0})
                    for d in range(7)
                ],
            }
        )
        self.company.rental_resource_calendar_id = always_open
        with patch.object(
            fields.Datetime, "now", return_value=datetime(2027, 1, 4, 8, 0, 0)
        ):
            start_dt, end_dt = self.min_rental._get_default_rental_dates(tz="UTC")
        self.assertEqual(self.min_rental._get_number_of_periods(start_dt, end_dt), 4)
        info = self.make_jsonrpc_request(
            "/website_sale/get_combination_info",
            {
                "product_template_id": self.min_rental.id,
                "product_id": self.min_rental.product_variant_id.id,
                "combination": [],
                "add_qty": 1,
            },
        )
        self.assertEqual(info["rental_duration"], 4)
        self.assertEqual(info["minimum_rental_qty"], 4)
        start = info["default_start_date"].split("+")[0]
        end = info["default_end_date"].split("+")[0]
        self.assertEqual(
            self.min_rental._get_number_of_periods(
                fields.Datetime.to_datetime(start), fields.Datetime.to_datetime(end)
            ),
            4,
        )

        cart = self.env["sale.order"].create(
            {"partner_id": self.partner.id, "website_id": self.website.id}
        )
        cart._cart_add(
            product_id=self.min_rental.product_variant_id.id,
            quantity=1,
            start_date=f"{mon.isoformat()} 09:00:00",
            end_date=f"{mon.isoformat()} 18:00:00",
        )
        cart.order_line.write({"product_uom_qty": 1})
        self.assertIn(self.min_rental.name, cart._get_rental_dates_error_message())
        self.assertIn("too short", cart._get_rental_dates_error_message())
