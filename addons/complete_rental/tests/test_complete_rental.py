# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, timedelta

from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestCompleteRental(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.customer = cls.env["res.partner"].create({"name": "Rental Client"})
        cls.product = cls.env["product.product"].create(
            {
                "name": "4K Cinema Camera Kit",
                "type": "consu",
                "is_rentable": True,
                "rental_fleet_qty": 2.0,
                "rental_late_fee_daily": 500.0,
                "rental_pricing_ids": [
                    Command.create({"duration": 1, "period_unit": "day", "price": 1000.0}),
                    Command.create({"duration": 1, "period_unit": "week", "price": 5000.0}),
                ],
            }
        )

    def test_rental_lifecycle_availability_late_fee_and_invoice(self):
        start = datetime(2026, 6, 1, 9, 0, 0)
        end = start + timedelta(days=6)  # 6 days -> weekly tier (5000) beats 6*1000 (6000)
        order1 = self.env["complete.rental.order"].create(
            {
                "partner_id": self.customer.id,
                "pickup_date": start,
                "return_date": end,
                "line_ids": [Command.create({"product_id": self.product.id, "quantity": 2.0})],
            }
        )
        self.assertAlmostEqual(order1.subtotal_amount, 10000.0, places=2)
        order1.action_confirm()
        self.assertEqual(order1.state, "confirmed")

        # Overlapping booking exceeding fleet capacity (2) is rejected
        order_clash = self.env["complete.rental.order"].create(
            {
                "partner_id": self.customer.id,
                "pickup_date": start + timedelta(days=2),
                "return_date": end + timedelta(days=2),
                "line_ids": [Command.create({"product_id": self.product.id, "quantity": 1.0})],
            }
        )
        with self.assertRaises(ValidationError):
            order_clash.action_confirm()

        # Pickup and 2-day late return -> 2 days * 500 * qty 2 = 2000 late fee
        order1.action_register_pickup(pickup_dt=start)
        self.assertEqual(order1.state, "picked_up")
        order1.action_register_return(return_dt=end + timedelta(days=2))
        self.assertEqual(order1.state, "returned")
        self.assertAlmostEqual(order1.late_fee_amount, 2000.0, places=2)
        self.assertAlmostEqual(order1.total_amount, 12000.0, places=2)

        # Invoice includes rental lines + late return fee
        order1.action_create_invoice()
        self.assertTrue(order1.invoice_id)
        self.assertEqual(order1.invoice_id.move_type, "out_invoice")
        self.assertEqual(len(order1.invoice_id.invoice_line_ids), 2)
