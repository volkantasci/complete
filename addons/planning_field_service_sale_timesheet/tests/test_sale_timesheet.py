# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, timedelta

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestFieldServiceSaleTimesheet(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.write({"field_service_travel_fees": True})
        cls.customer = cls.env["res.partner"].create({"name": "Northwind Cold Storage"})
        cls.technician = cls.env["hr.employee"].create({"name": "Elena Vance"})
        cls.material = cls.env["product.product"].create(
            {
                "name": "HEPA Filter Cartridge",
                "type": "consu",
                "is_storable": True,
                "list_price": 24.0,
                "sale_ok": True,
            }
        )
        cls.travel_product = cls.env.ref(
            "planning_field_service_sale_timesheet.field_service_product_travel_invoice"
        )
        cls.service_product = cls.env.ref(
            "planning_field_service_sale_timesheet.field_service_product"
        )
        cls.project = cls.env.ref("planning_field_service_sale_timesheet.fsm_project")
        cls.role = cls.env.ref(
            "planning_field_service_sale_timesheet.field_service_technician_role"
        )

    def _create_slot(self, **extra):
        start = datetime.utcnow().replace(microsecond=0) - timedelta(hours=2)
        vals = {
            "partner_id": self.customer.id,
            "start_datetime": start,
            "end_datetime": start + timedelta(hours=2),
            "allocated_hours": 2.0,
            "company_id": self.company.id,
            "resource_ids": [Command.set([self.technician.resource_id.id])],
            "role_id": self.role.id,
        }
        vals.update(extra)
        slot = self.env["planning.slot"].create(vals)
        slot.write({"state": "3_in_progress"})
        return slot

    def test_a7_catalog_complete_and_travel_fee(self):
        slot = self._create_slot()
        qty = slot._update_fsm_catalog_quantity(self.material, 2.0)
        self.assertEqual(qty["quantity"], 2.0)
        order = slot._get_fsm_sale_order()
        self.assertTrue(order)
        self.assertEqual(order.state, "sale")
        self.assertEqual(slot.sale_order_id, order)
        # Completing generates rounded timesheets on the configured project
        slot.action_complete()
        self.assertEqual(slot.state, "4_completed")
        timesheets = slot.intervention_timesheet_ids
        self.assertTrue(timesheets)
        self.assertEqual(timesheets[0].project_id, self.project)
        self.assertEqual(timesheets[0].planning_slot_id, slot)
        # Travel fee fixed mode appends a quantity-1 line for the travel product
        travel_lines = order.order_line.filtered(
            lambda line: line.product_id == self.travel_product.product_variant_id
        )
        self.assertEqual(len(travel_lines), 1)
        self.assertEqual(travel_lines.product_uom_qty, 1.0)
        # Non-warranty material line retains the catalog unit price
        material_line = order.order_line.filtered(lambda line: line.product_id == self.material)
        self.assertEqual(material_line.price_unit, 24.0)

    def test_a7_under_warranty_zeroes_prices(self):
        slot = self._create_slot(under_warranty=True)
        slot._update_fsm_catalog_quantity(self.material, 1.0)
        slot.action_complete()
        order = slot.sale_order_id
        material_line = order.order_line.filtered(lambda line: line.product_id == self.material)
        self.assertTrue(material_line)
        self.assertEqual(material_line.price_unit, 0.0)  # warranty zero price

    def test_a7_travel_product_delete_guard(self):
        with self.assertRaises(UserError):
            self.travel_product.unlink()
        with self.assertRaises(UserError):
            self.travel_product.write({"type": "consu"})

    def test_a7_sale_order_linkage_and_counts(self):
        slot = self._create_slot()
        order = self.env["sale.order"].create(
            {
                "partner_id": self.customer.id,
                "planning_slot_id": slot.id,
                "order_line": [
                    Command.create({"product_id": self.material.id, "product_uom_qty": 1.0}),
                ],
            }
        )
        self.assertEqual(order.intervention_count, 1)
        self.assertEqual(slot.quotations_count, 1)
        action = slot.action_view_quotations()
        self.assertEqual(action["res_model"], "sale.order")
        self.assertIn(order.id, action["domain"][0][2])
