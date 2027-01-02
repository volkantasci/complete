# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestWebsiteSaleRentingPlanning(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create({"name": "Online Rental Customer"})
        cls.product = cls.env["product.product"].create(
            {"name": "Rental Camera Kit", "type": "consu", "list_price": 90.0,
             "rent_periodicity": "days", "sale_ok": True, "website_published": True}
        )
        now = fields.Datetime.now().replace(microsecond=0)
        cls.now = now
        cls.rental = cls.env["sale.order"].create(
            {
                "partner_id": cls.partner.id,
                "rental_start_date": now + timedelta(days=1),
                "rental_return_date": now + timedelta(days=4),
                "order_line": [
                    Command.create({"product_id": cls.product.id, "product_uom_qty": 1})
                ],
            }
        )

    def test_rental_order_fields_and_action(self):
        self.assertTrue(self.rental.is_rental_order)
        self.assertEqual(self.rental.planning_rental_slot_count, 0)
        action = self.rental.action_view_rental_planning()
        self.assertEqual(action["res_model"], "planning.slot")
        self.assertEqual(action["domain"], [("rental_order_id", "=", self.rental.id)])

    def test_create_rental_shift(self):
        action = self.rental.action_create_rental_shift()
        self.assertEqual(action["res_model"], "planning.slot")
        slot = self.env["planning.slot"].browse(action["res_id"])
        self.assertEqual(slot.rental_order_id, self.rental)
        self.assertEqual(slot.start_datetime, self.rental.rental_start_date)
        self.assertEqual(slot.end_datetime, self.rental.rental_return_date)
        self.assertAlmostEqual(slot.allocated_hours, 72.0, places=2)
        self.assertEqual(self.rental.planning_rental_slot_count, 1)

    def test_non_rental_order_rejected(self):
        order = self.env["sale.order"].create(
            {"partner_id": self.partner.id,
             "order_line": [Command.create({"product_id": self.product.id, "product_uom_qty": 1})]}
        )
        self.assertFalse(order.is_rental_order)
        with self.assertRaises(UserError):
            order.action_create_rental_shift()

    def test_planning_slot_view_and_smart_button(self):
        slot_form = self.env["planning.slot"].get_view(
            self.env.ref("planning.complete_planning_slot_form").id, "form"
        )["arch"]
        self.assertIn("rental_order_id", slot_form)
        order_form = self.env["sale.order"].get_view(
            self.env.ref("sale.view_order_form").id, "form"
        )["arch"]
        self.assertIn("action_view_rental_planning", order_form)
        self.assertIn("planning_rental_slot_count", order_form)