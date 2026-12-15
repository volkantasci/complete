# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, timedelta

from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestFieldServiceSaleStock(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.customer = cls.env["res.partner"].create({"name": "Harborview Medical"})
        cls.tech_user = cls.env["res.users"].create(
            {
                "name": "Van Technician A",
                "login": "fsm_van_tech_a",
                "group_ids": [
                    Command.set(
                        [
                            cls.env.ref("base.group_user").id,
                            cls.env.ref("planning.group_planning_user").id,
                        ]
                    )
                ],
            }
        )
        cls.tech_emp = cls.env["hr.employee"].create(
            {"name": "Van Technician A", "user_id": cls.tech_user.id}
        )
        cls.warehouse_van = cls.env["stock.warehouse"].create(
            {
                "name": "Van 01",
                "code": "V01",
                "company_id": cls.company.id,
            }
        )
        cls.warehouse_other = cls.env["stock.warehouse"].create(
            {
                "name": "Van 02",
                "code": "V02",
                "company_id": cls.company.id,
            }
        )
        cls.thermostat = cls.env["product.product"].create(
            {
                "name": "Smart Thermostat Controller",
                "type": "consu",
                "is_storable": True,
                "tracking": "serial",
                "list_price": 120.0,
                "sale_ok": True,
            }
        )
        cls.filters = cls.env["product.product"].create(
            {
                "name": "Air Filter",
                "type": "consu",
                "is_storable": True,
                "list_price": 15.0,
                "sale_ok": True,
            }
        )
        cls.lot = cls.env["stock.lot"].create(
            {
                "name": "ST-2026-001",
                "product_id": cls.thermostat.id,
                "company_id": cls.company.id,
            }
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.thermostat, cls.warehouse_van.lot_stock_id, 1.0, lot_id=cls.lot
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.filters, cls.warehouse_van.lot_stock_id, 10.0
        )
        cls.vehicle = cls.env["planning.vehicle.warehouse"].create(
            {
                "warehouse_id": cls.warehouse_van.id,
                "user_ids": [Command.set([cls.tech_user.id])],
            }
        )

    def test_a8_vehicle_warehouse_constraints_and_sync(self):
        self.tech_user.invalidate_recordset(["property_warehouse_id"])
        self.assertEqual(
            self.tech_user.with_company(self.company).property_warehouse_id,
            self.warehouse_van,
        )
        # Same warehouse mapped twice is refused
        with self.assertRaises(ValidationError):
            self.env["planning.vehicle.warehouse"].create({"warehouse_id": self.warehouse_van.id})
        # Same user on another vehicle in the same company is refused
        with self.assertRaises(ValidationError):
            self.env["planning.vehicle.warehouse"].create(
                {
                    "warehouse_id": self.warehouse_other.id,
                    "user_ids": [Command.set([self.tech_user.id])],
                }
            )
        # Writing the warehouse updates the user's default warehouse
        extra_wh = self.env["stock.warehouse"].create(
            {"name": "Van 03", "code": "V03", "company_id": self.company.id}
        )
        new_user = self.env["res.users"].create({"name": "Second Tech", "login": "fsm_van_tech_b"})
        vehicle2 = self.env["planning.vehicle.warehouse"].create(
            {
                "warehouse_id": extra_wh.id,
                "user_ids": [Command.set([new_user.id])],
            }
        )
        self.assertEqual(new_user.with_company(self.company).property_warehouse_id, extra_wh)
        vehicle2.unlink_vehicle()
        new_user.invalidate_recordset(["property_warehouse_id"])
        self.assertFalse(new_user.with_company(self.company).property_warehouse_id)

    def _create_intervention(self):
        start = datetime.combine(datetime.utcnow().date(), datetime.min.time()) + timedelta(
            days=1, hours=9
        )
        order = self.env["sale.order"].create(
            {
                "partner_id": self.customer.id,
                "warehouse_id": self.warehouse_van.id,
            }
        )
        slot = self.env["planning.slot"].create(
            {
                "partner_id": self.customer.id,
                "sale_order_id": order.id,
                "start_datetime": start,
                "end_datetime": start + timedelta(hours=2),
                "allocated_hours": 2.0,
                "company_id": self.company.id,
                "resource_ids": [Command.set([self.tech_emp.resource_id.id])],
            }
        )
        order.planning_slot_id = slot.id
        slot.write({"state": "3_in_progress"})
        return slot, order

    def test_a8_tracking_wizard_and_delivery_validation(self):
        slot, order = self._create_intervention()
        line = self.env["sale.order.line"].create(
            {
                "order_id": order.id,
                "product_id": self.thermostat.id,
                "product_uom_qty": 1.0,
                "planning_slot_id": slot.id,
            }
        )
        order.with_context(generate_planning_slot=False).action_confirm()
        self.assertFalse(order.locked)
        wizard_action = line.product_id.with_context(
            active_model="planning.slot", active_id=slot.id
        ).action_assign_serial()
        self.assertEqual(wizard_action["res_model"], "field.service.stock.tracking")
        wizard = self.env["field.service.stock.tracking"].browse(wizard_action["res_id"])
        wizard.tracking_line_ids.lot_id = self.lot
        wizard.generate_lot()
        self.assertEqual(line.fsm_lot_id, self.lot)
        self.assertTrue(slot.deliveries_total >= 1)
        slot.write({"state": "3_in_progress"})
        slot._validate_stock()
        pickings = slot._get_fsm_pickings()
        self.assertTrue(pickings)
        self.assertTrue(all(p.state == "done" for p in pickings))
        self.assertIn(self.lot, slot.lot_ids)
        self.assertEqual(slot.deliveries_done, len(pickings))
