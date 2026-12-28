# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from datetime import datetime, timedelta
from unittest.mock import patch

from odoo import Command, fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import Form, HttpCase, TransactionCase, tagged
from odoo.tools import mute_logger
from psycopg2 import IntegrityError


@tagged("post_install", "-at_install")
class TestSaleRenting(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.partner = cls.env["res.partner"].create(
            {"name": "Northgate Production House", "email": "rent@northgate.example"}
        )
        cls.camera_tmpl = cls.env["product.template"].create(
            {
                "name": "Cinema Lens Kit",
                "type": "consu",
                "sale_ok": True,
                "purchase_ok": False,
                "list_price": 120.0,
                "rent_periodicity": "days",
                "pickup_time": 9.0,
                "return_time": 18.0,
            }
        )
        cls.camera = cls.camera_tmpl.product_variant_id
        cls.waiver_tmpl = cls.env["product.template"].create(
            {
                "name": "Equipment Damage Waiver",
                "type": "service",
                "sale_ok": True,
                "purchase_ok": False,
                "list_price": 35.0,
            }
        )
        cls.waiver = cls.waiver_tmpl.product_variant_id
        cls.pricelist = cls.env["product.pricelist"].create(
            {"name": "Standard Rental Tariff", "currency_id": cls.company.currency_id.id}
        )

    def _make_rental_order(
        self, start_dt: datetime, end_dt: datetime, qty: float = 1.0, extra_lines=None
    ):
        lines = [Command.create({"product_id": self.camera.id, "product_uom_qty": qty})]
        if extra_lines:
            lines.extend(extra_lines)
        return self.env["sale.order"].create(
            {
                "partner_id": self.partner.id,
                "pricelist_id": self.pricelist.id,
                "rental_start_date": start_dt,
                "rental_return_date": end_dt,
                "order_line": lines,
            }
        )

    def test_a01_rental_product_defaults_and_display_price(self):
        action = self.env["ir.actions.actions"]._for_xml_id(
            "sale_renting.rental_product_template_action"
        )
        ctx = self.env["ir.actions.act_window"].sudo().browse(action["id"]).context
        parsed_ctx = eval(ctx, {})  # noqa: S307
        with Form(self.env["product.template"].with_context(**parsed_ctx)) as form:
            form.name = "Boom Pole Set"
            form.list_price = 120.0
            tmpl = form.save()
        self.assertTrue(tmpl.sale_ok)
        self.assertFalse(tmpl.purchase_ok)
        self.assertEqual(tmpl.type, "consu")
        self.assertEqual(tmpl.rent_periodicity, "days")
        self.assertEqual(tmpl.pickup_time, 9.0)
        self.assertEqual(tmpl.return_time, 18.0)
        self.assertIn("/ Day", tmpl.display_price)
        self.assertIn("120.00", tmpl.display_price)
        self.assertFalse(tmpl._has_multiple_uoms())

    def test_a02_periodicity_swap_and_time_constraints(self):
        tmpl = self.env["product.template"].create(
            {
                "name": "Field Recorder",
                "sale_ok": True,
                "list_price": 50.0,
                "rent_periodicity": "days",
                "pickup_time": 9.0,
                "return_time": 18.0,
            }
        )
        with Form(tmpl) as form:
            form.rent_periodicity = "nights"
            self.assertEqual(form.pickup_time, 18.0)
            self.assertEqual(form.return_time, 9.0)
        with mute_logger("odoo.sql_db"), self.assertRaises(IntegrityError), self.cr.savepoint():
            tmpl.write({"rent_periodicity": "nights", "pickup_time": 9.0, "return_time": 18.0})
        with mute_logger("odoo.sql_db"), self.assertRaises(IntegrityError), self.cr.savepoint():
            tmpl.write({"pickup_time": 24.0})
        with mute_logger("odoo.sql_db"), self.assertRaises(IntegrityError), self.cr.savepoint():
            tmpl.write({"return_time": -1.0})

    def test_a03_rental_combo_periodicity_consistency(self):
        hourly = self.env["product.template"].create(
            {
                "name": "Wireless Mic",
                "sale_ok": True,
                "list_price": 15.0,
                "rent_periodicity": "hours",
            }
        )
        combo_bad = self.env["product.combo"].create(
            {
                "name": "Mixed Audio Choice",
                "combo_item_ids": [Command.create({"product_id": hourly.product_variant_id.id})],
            }
        )
        combo_good = self.env["product.combo"].create(
            {
                "name": "Daily Camera Choice",
                "combo_item_ids": [Command.create({"product_id": self.camera.id})],
            }
        )
        with self.assertRaises(ValidationError):
            self.env["product.template"].create(
                {
                    "name": "Invalid Rental Bundle",
                    "type": "combo",
                    "sale_ok": True,
                    "rent_periodicity": "days",
                    "combo_ids": [Command.set([combo_bad.id])],
                }
            )
        valid_bundle = self.env["product.template"].create(
            {
                "name": "Valid Daily Bundle",
                "type": "combo",
                "sale_ok": True,
                "rent_periodicity": "days",
                "combo_ids": [Command.set([combo_good.id])],
            }
        )
        self.assertEqual(valid_bundle.rent_periodicity, "days")

    def test_a04_interval_aware_pricelist_pricing(self):
        # Friday 2026-12-11 09:00 -> Monday 2026-12-14 18:00 (3d 9h => 4 Days)
        # Weekend rule $150 active Saturday 2026-12-12 00:00 -> Monday 2026-12-14 00:00
        self.env["product.pricelist.item"].create(
            {
                "pricelist_id": self.pricelist.id,
                "applied_on": "1_product",
                "product_tmpl_id": self.camera_tmpl.id,
                "compute_price": "fixed",
                "fixed_price": 150.0,
                "date_start": datetime(2026, 12, 12, 0, 0, 0),
                "date_end": datetime(2026, 12, 14, 0, 0, 0),
            }
        )
        order = self._make_rental_order(
            datetime(2026, 12, 11, 9, 0, 0),
            datetime(2026, 12, 14, 18, 0, 0),
            qty=1.0,
        )
        line = order.order_line[0]
        self.assertTrue(line.is_rental)
        self.assertIn("4 Days", line.name)
        self.assertAlmostEqual(line.price_unit, 540.0, places=2)

    def test_a05_default_rental_dates_snap_to_working_calendar(self):
        mon_fri = self.env["resource.calendar"].create(
            {
                "name": "Mon-Fri Rental Desk",
                "attendance_ids": [
                    Command.create(
                        {
                            "dayofweek": str(d),
                            "hour_from": 8.0,
                            "hour_to": 17.0,
                        }
                    )
                    for d in range(5)
                ],
            }
        )
        self.company.rental_resource_calendar_id = mon_fri
        friday_evening = datetime(2026, 12, 11, 20, 30, 0)
        with patch.object(fields.Datetime, "now", return_value=friday_evening):
            start_dt, end_dt = self.camera_tmpl._get_default_rental_dates(tz="UTC")
        self.assertEqual(start_dt.weekday(), 0)  # Monday
        self.assertEqual(start_dt.hour, 9)
        self.assertEqual(end_dt.weekday(), 0)
        self.assertEqual(end_dt.hour, 18)

    def test_a06_extending_return_date_updates_only_rental_lines(self):
        order = self._make_rental_order(
            datetime(2026, 12, 1, 9, 0, 0),
            datetime(2026, 12, 3, 18, 0, 0),
            qty=1.0,
            extra_lines=[Command.create({"product_id": self.waiver.id, "product_uom_qty": 1.0})],
        )
        cam_line = order.order_line.filtered(lambda row: row.product_id == self.camera)
        waiver_line = order.order_line.filtered(lambda row: row.product_id == self.waiver)
        self.assertIn("3 Days", cam_line.name)
        self.assertAlmostEqual(cam_line.price_unit, 360.0, places=2)
        self.assertAlmostEqual(waiver_line.price_unit, 35.0, places=2)

        order.write({"rental_return_date": datetime(2026, 12, 5, 18, 0, 0)})
        self.assertIn("5 Days", cam_line.name)
        self.assertAlmostEqual(cam_line.price_unit, 600.0, places=2)
        self.assertAlmostEqual(waiver_line.price_unit, 35.0, places=2)
        self.assertNotIn("Days", waiver_line.name or "")

    def test_a07_non_rental_sales_order_unaffected(self):
        plain = self.env["sale.order"].create(
            {
                "partner_id": self.partner.id,
                "order_line": [
                    Command.create({"product_id": self.waiver.id, "product_uom_qty": 2.0})
                ],
            }
        )
        plain.action_confirm()
        self.assertFalse(plain.is_rental_order)
        self.assertFalse(plain.rental_status)
        self.assertFalse(plain.has_pickable_lines)
        self.assertNotIn(plain, self.env["sale.order"].search([("is_rental_order", "=", True)]))

    def test_a08_rental_period_coherence_constraint(self):
        ts = datetime(2026, 12, 10, 9, 0, 0)
        with self.assertRaises(IntegrityError), self.cr.savepoint(), mute_logger("odoo.sql_db"):
            self._make_rental_order(ts, ts)
        with self.assertRaises(IntegrityError), self.cr.savepoint(), mute_logger("odoo.sql_db"):
            self._make_rental_order(ts + timedelta(hours=2), ts)

    def test_a09_a10_a11_handover_lifecycle_and_chatter(self):
        now = fields.Datetime.now().replace(microsecond=0)
        start = now + timedelta(days=1)
        end = now + timedelta(days=4)
        baseline_in_rent = self.camera.qty_in_rent
        order = self._make_rental_order(start, end, qty=3.0)
        order.action_confirm()
        line = order.order_line[0]

        # A9: Reserved
        self.assertEqual(order.rental_status, "pickup")
        self.assertEqual(order.next_action_date, start)
        self.assertFalse(order.is_late)
        self.assertTrue(order.has_pickable_lines)
        self.assertFalse(order.has_returnable_lines)

        # A10: Partial pickup of 2 units
        pick_act = order.action_open_pickup()
        wizard = self.env["rental.order.wizard"].with_context(**pick_act["context"]).create({})
        self.assertEqual(wizard.rental_wizard_line_ids.qty_delivered, 3.0)
        wizard.rental_wizard_line_ids.qty_delivered = 2.0
        wizard.apply()
        self.assertEqual(line.qty_delivered, 2.0)
        self.camera.invalidate_recordset(["qty_in_rent"])
        self.assertEqual(self.camera.qty_in_rent, baseline_in_rent + 2.0)
        self.assertEqual(order.rental_status, "return")
        self.assertEqual(order.next_action_date, end)
        self.assertTrue(order.has_pickable_lines)
        self.assertTrue(order.has_returnable_lines)
        self.assertTrue(any("Pickup:" in (msg.body or "") for msg in order.message_ids))

        # A11: Over-return blocked
        ret_act = order.action_open_return()
        with self.assertRaises(ValidationError):
            bad_wiz = self.env["rental.order.wizard"].with_context(**ret_act["context"]).create({})
            bad_wiz.rental_wizard_line_ids.qty_returned = 3.0
            bad_wiz.apply()

        # Return 2 -> back to pickup (1 unpicked remaining)
        ret_wiz = self.env["rental.order.wizard"].with_context(**ret_act["context"]).create({})
        ret_wiz.apply()
        self.assertEqual(line.qty_returned, 2.0)
        self.assertEqual(order.rental_status, "pickup")
        self.assertTrue(any("Return:" in (msg.body or "") for msg in order.message_ids))

        # Pick up & return final 1 -> returned
        pick_act2 = order.action_open_pickup()
        wiz2 = self.env["rental.order.wizard"].with_context(**pick_act2["context"]).create({})
        self.assertEqual(wiz2.rental_wizard_line_ids.qty_delivered, 1.0)
        wiz2.apply()
        ret_act2 = order.action_open_return()
        ret_wiz2 = self.env["rental.order.wizard"].with_context(**ret_act2["context"]).create({})
        ret_wiz2.apply()
        self.assertEqual(order.rental_status, "returned")
        self.assertFalse(order.has_pickable_lines)
        self.assertFalse(order.has_returnable_lines)
        self.camera.invalidate_recordset(["qty_in_rent"])
        self.assertEqual(self.camera.qty_in_rent, baseline_in_rent)

    def test_a12_dashboard_summary_counts(self):
        before = self.env["sale.order"].retrieve_rental_dashboard()
        now = fields.Datetime.now().replace(microsecond=0)
        self._make_rental_order(now + timedelta(days=2), now + timedelta(days=4))
        sent = self._make_rental_order(now + timedelta(days=3), now + timedelta(days=5))
        sent.state = "sent"
        late_ret = self._make_rental_order(now - timedelta(days=4), now - timedelta(days=1))
        late_ret.action_confirm()
        late_ret.order_line.qty_delivered = 1.0
        after = self.env["sale.order"].retrieve_rental_dashboard()
        self.assertEqual(after["to_confirm"], before["to_confirm"] + 2)
        self.assertEqual(after["returns"], before["returns"] + 1)
        self.assertEqual(after["late"], before["late"] + 1)

    def test_a13_gantt_reschedule_reprice_and_guards(self):
        order = self._make_rental_order(
            datetime(2026, 12, 1, 9, 0, 0),
            datetime(2026, 12, 3, 18, 0, 0),
            qty=1.0,
        )
        order.action_confirm()
        line = order.order_line[0]
        res = line.web_gantt_write({"return_date": "2026-12-05 18:00:00"})
        self.assertTrue(any(n["code"] == "rental_price_update" for n in res["notifications"]))
        self.assertAlmostEqual(line.price_unit, 600.0, places=2)
        self.assertIn("5 Days", line.name)

        line.qty_delivered = 1.0
        with self.assertRaises(UserError):
            line.web_gantt_write({"start_date": "2026-12-02 09:00:00"})
        line.qty_returned = 1.0
        with self.assertRaises(UserError):
            line.web_gantt_write({"return_date": "2026-12-06 18:00:00"})

    def test_a14_rental_analysis_daily_proration_and_multicompany(self):
        order = self._make_rental_order(
            datetime(2026, 12, 4, 9, 0, 0),
            datetime(2026, 12, 7, 18, 0, 0),
            qty=2.0,
        )
        order.order_line.write({"price_unit": 200.0})
        order.action_confirm()
        self.env.flush_all()
        rows = self.env["sale.rental.report"].search(
            [("order_id", "=", order.id)], order="date asc"
        )
        self.assertEqual(len(rows), 4)
        for row in rows:
            self.assertAlmostEqual(row.quantity, 2.0, places=2)
            self.assertAlmostEqual(row.price, 100.0, places=2)

        other_company = self.env["res.company"].create({"name": "Isolated Rental Branch"})
        sales_user = self.env["res.users"].create(
            {
                "name": "Branch Rep",
                "login": "branch_rental_rep",
                "company_id": other_company.id,
                "company_ids": [Command.set([other_company.id])],
                "group_ids": [Command.set([self.env.ref("sales_team.group_sale_salesman").id])],
            }
        )
        hidden = (
            self.env["sale.rental.report"]
            .with_user(sales_user)
            .with_company(other_company)
            .search([("order_id", "=", order.id)])
        )
        self.assertFalse(hidden)

    def test_a15_receipt_and_sale_order_report_rendering(self):
        order = self._make_rental_order(
            datetime(2026, 12, 4, 9, 0, 0),
            datetime(2026, 12, 6, 18, 0, 0),
            qty=2.0,
        )
        order.action_confirm()
        order.order_line.write({"qty_delivered": 2.0, "qty_returned": 1.0})
        receipt_html, _ = self.env["ir.actions.report"]._render_qweb_html(
            "sale_renting.action_report_rental_saleorder", order.ids
        )
        text = receipt_html.decode("utf-8")
        self.assertIn("Pickup Receipt #", text)
        self.assertIn("Cinema Lens Kit", text)
        self.assertIn(self.partner.name, text)

        so_html, _ = self.env["ir.actions.report"]._render_qweb_html(
            "sale.action_report_saleorder", order.ids
        )
        so_text = so_html.decode("utf-8")
        self.assertIn("Pick-up", so_text)
        self.assertIn("Return", so_text)
        self.assertEqual(
            order._get_portal_return_action().id,
            self.env.ref("sale_renting.rental_order_action").id,
        )
        extra = self.env["product.template"]._get_additional_configurator_data(
            self.camera_tmpl,
            datetime(2026, 12, 4, 9, 0, 0),
            self.company.currency_id,
            self.pricelist,
            start_date=datetime(2026, 12, 4, 9, 0, 0),
            end_date=datetime(2026, 12, 6, 18, 0, 0),
        )
        self.assertEqual(extra.get("price_info"), "/ 3 Days")

    def test_a33_rented_qty_secondary_unit_signed_and_unrounded(self):
        """A33: qty_in_rent converts secondary-line units without rounding, signed."""
        unit = self.env["uom.uom"].create(
            {
                "name": "Lens Kit Third",
                "relative_uom_id": self.camera.uom_id.id,
                "relative_factor": 0.3333,
            }
        )
        self.camera_tmpl.write({"uom_ids": [Command.link(unit.id)]})
        now = fields.Datetime.now().replace(microsecond=0)
        order = self.env["sale.order"].create(
            {
                "partner_id": self.partner.id,
                "pricelist_id": self.pricelist.id,
                "rental_start_date": now + timedelta(days=1),
                "rental_return_date": now + timedelta(days=3),
                "order_line": [
                    Command.create(
                        {
                            "product_id": self.camera.id,
                            "product_uom_qty": 2.0,
                        }
                    ),
                    Command.create(
                        {
                            "product_id": self.camera.id,
                            "product_uom_qty": 2.0,
                            "product_uom_id": unit.id,
                        }
                    ),
                ],
            }
        )
        order.action_confirm()
        line_main, line_secondary = order.order_line[0], order.order_line[1]
        line_main.write({"qty_delivered": 2.0, "qty_returned": 0.5})
        line_secondary.write({"qty_delivered": 2.0, "qty_returned": 0.0})
        self.camera.invalidate_recordset(["qty_in_rent"])
        # (2.0 - 0.5) + (2.0 * 0.3333) = 2.1666; not rounded to 2.17 or 2
        self.assertAlmostEqual(self.camera.qty_in_rent, 1.5 + 0.6666, places=6)
        # The converted quantity is not rounded to 2.17 before being added.
        self.assertNotEqual(self.camera.qty_in_rent, 2.17)

        # Returned beyond delivered reduces the total below zero instead of clamping
        line_main.write({"qty_delivered": 1.0, "qty_returned": 4.0})
        line_secondary.write({"qty_delivered": 0.0, "qty_returned": 0.0})
        self.camera.invalidate_recordset(["qty_in_rent"])
        self.assertAlmostEqual(self.camera.qty_in_rent, -3.0, places=6)
        self.camera_tmpl.invalidate_recordset(["qty_in_rent"])
        self.assertAlmostEqual(self.camera_tmpl.qty_in_rent, -3.0, places=6)

    def test_a34_rental_duration_note_only_on_rentable_lines(self):
        """A34: non-rentable line on a rental order gets no duration note."""
        order = self._make_rental_order(
            datetime(2026, 12, 1, 9, 0, 0),
            datetime(2026, 12, 3, 18, 0, 0),
            qty=1.0,
            extra_lines=[Command.create({"product_id": self.waiver.id, "product_uom_qty": 1.0})],
        )
        cam_line = order.order_line.filtered(lambda row: row.product_id == self.camera)
        waiver_line = order.order_line.filtered(lambda row: row.product_id == self.waiver)
        self.assertIn("3 Days", cam_line.name)
        self.assertNotIn("Days", waiver_line.name)
        waiver_line.write({"name": "Waiver"})
        self.assertNotIn(
            "Days", waiver_line._get_sale_order_line_multiline_description_sale()
        )

        plain = self.env["sale.order"].create(
            {
                "partner_id": self.partner.id,
                "order_line": [
                    Command.create({"product_id": self.waiver.id, "product_uom_qty": 1.0})
                ],
            }
        )
        self.assertNotIn("Days", plain.order_line.name)
        self.assertFalse(plain.is_rental_order)

    def test_a35_rental_analysis_secondary_unit_formula_and_column(self):
        """A35: report uses line factor / template factor and the template unit column."""
        unit = self.env["uom.uom"].create(
            {
                "name": "Lens Kit Dozen",
                "relative_uom_id": self.camera.uom_id.id,
                "relative_factor": 12.0,
            }
        )
        self.camera_tmpl.write({"uom_ids": [Command.link(unit.id)]})
        order = self.env["sale.order"].create(
            {
                "partner_id": self.partner.id,
                "pricelist_id": self.pricelist.id,
                "rental_start_date": datetime(2026, 12, 4, 9, 0, 0),
                "rental_return_date": datetime(2026, 12, 5, 18, 0, 0),
                "order_line": [
                    Command.create(
                        {
                            "product_id": self.camera.id,
                            "product_uom_qty": 2.0,
                            "product_uom_id": unit.id,
                            "price_unit": 240.0,
                        }
                    )
                ],
            }
        )
        order.action_confirm()
        line = order.order_line[0]
        line.write({"qty_delivered": 1.0, "qty_returned": 0.5})
        self.env.flush_all()
        rows = self.env["sale.rental.report"].search(
            [("order_id", "=", order.id)], order="date asc"
        )
        self.assertEqual(len(rows), 2)
        for row in rows:
            # quantity = qty * line.factor (12) / template.factor (1)
            self.assertAlmostEqual(row.quantity, 24.0, places=4)
            self.assertAlmostEqual(row.qty_delivered, 12.0, places=4)
            self.assertAlmostEqual(row.qty_returned, 6.0, places=4)
            self.assertEqual(row.product_uom_id, self.camera.uom_id)
            # Baseline price: subtotal (2 x 240) divided by the two rental days.
            self.assertAlmostEqual(row.price, 240.0, places=2)



@tagged("post_install", "-at_install")
class TestSaleRentingPortal(HttpCase):
    def test_a15_portal_page_shows_rental_dates(self):
        partner = self.env["res.partner"].create({"name": "Portal Client Co"})
        prod = self.env["product.template"].create(
            {
                "name": "Portal Tripod",
                "type": "consu",
                "sale_ok": True,
                "list_price": 40.0,
                "rent_periodicity": "days",
                "pickup_time": 9.0,
                "return_time": 18.0,
            }
        ).product_variant_id
        order = self.env["sale.order"].create(
            {
                "partner_id": partner.id,
                "rental_start_date": datetime(2026, 12, 10, 9, 0, 0),
                "rental_return_date": datetime(2026, 12, 12, 18, 0, 0),
                "order_line": [Command.create({"product_id": prod.id, "product_uom_qty": 1.0})],
            }
        )
        order._portal_ensure_token()
        resp = self.url_open(order.get_portal_url())
        self.assertEqual(resp.status_code, 200)
        self.assertIn("Pick Up", resp.text)
        self.assertIn("Return", resp.text)
