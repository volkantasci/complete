# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, timedelta

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestFieldServiceStock(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        equipment_group = cls.env.ref("planning.group_field_service_allow_equipment")
        base_user = cls.env.ref("base.group_user")
        base_user.write({"implied_ids": [Command.link(equipment_group.id)]})
        cls.customer = cls.env["res.partner"].create({"name": "Cedar Ridge Hotel"})
        cls.other_customer = cls.env["res.partner"].create({"name": "Other Owner"})
        cls.product = cls.env["product.product"].create(
            {
                "name": "Chiller Unit",
                "type": "consu",
                "is_storable": True,
                "tracking": "serial",
            }
        )
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.company.id)], limit=1
        )
        if not cls.warehouse:
            cls.warehouse = cls.env["stock.warehouse"].create(
                {"name": "FSM Main", "code": "FSM", "company_id": cls.company.id}
            )
        cls.lot = cls.env["stock.lot"].create(
            {
                "name": "CHILLER-HV-401",
                "product_id": cls.product.id,
                "company_id": cls.company.id,
                "partner_ids": [Command.set([cls.customer.id])],
            }
        )
        cls.lot_other = cls.env["stock.lot"].create(
            {
                "name": "OTHER-001",
                "product_id": cls.product.id,
                "company_id": cls.company.id,
                "partner_ids": [Command.set([cls.other_customer.id])],
            }
        )
        cls.undelivered = cls.env["stock.lot"].create(
            {
                "name": "CHILLER-UNDELIVERED",
                "product_id": cls.product.id,
                "company_id": cls.company.id,
                "partner_ids": [Command.set([cls.customer.id])],
            }
        )
        cls.manual = cls.env["product.document"].create(
            {
                "name": "Chiller Installation Guide.pdf",
                "res_model": "product.template",
                "res_id": cls.product.product_tmpl_id.id,
                "raw": "Q2hpbGxlciBpbnN0YWxsYXRpb24gZ3VpZGUu",
                "mimetype": "text/plain",
            }
        )
        cls.picking = cls._validated_delivery(cls, cls.lot)

    def _validated_delivery(self, lot):
        """Create a validated outgoing transfer from stock to a customer location."""
        stock_loc = self.warehouse.lot_stock_id
        customer_loc = self.env.ref("stock.stock_location_customers")
        self.env["stock.quant"]._update_available_quantity(self.product, stock_loc, 1.0, lot_id=lot)
        picking = self.env["stock.picking"].create(
            {
                "picking_type_id": self.warehouse.out_type_id.id,
                "location_id": stock_loc.id,
                "location_dest_id": customer_loc.id,
                "move_ids": [
                    Command.create(
                        {
                            "product_id": self.product.id,
                            "product_uom_qty": 1.0,
                            "location_id": stock_loc.id,
                            "location_dest_id": customer_loc.id,
                            "move_line_ids": [
                                Command.create(
                                    {
                                        "product_id": self.product.id,
                                        "lot_id": lot.id,
                                        "quantity": 1.0,
                                        "location_id": stock_loc.id,
                                        "location_dest_id": customer_loc.id,
                                    }
                                )
                            ],
                        }
                    )
                ],
            }
        )
        picking.action_confirm()
        picking.move_ids.move_line_ids.quantity = 1.0
        picking.button_validate()
        return picking

    def _create_slot(self, **extra):
        start = datetime.combine(datetime.utcnow().date(), datetime.min.time()) + timedelta(
            days=1, hours=10
        )
        vals = {
            "partner_id": self.customer.id,
            "start_datetime": start,
            "end_datetime": start + timedelta(hours=2),
            "company_id": self.company.id,
        }
        vals.update(extra)
        return self.env["planning.slot"].create(vals)

    def test_a6_equipment_link_filter_and_documents(self):
        slot = self._create_slot(lot_ids=[Command.set([self.lot.id])])
        self.assertEqual(slot.lot_ids, self.lot)
        self.assertEqual(slot.product_document_count, 1)
        self.assertEqual(len(slot._get_product_documents()), 1)
        action = slot.action_open_documents()
        self.assertEqual(action["res_model"], "product.document")
        self.assertIn(("id", "in", self.manual.ids), action["domain"])
        # Assigning a serial of another commercial partner is stripped by the inverse
        slot.write({"lot_ids": [Command.link(self.lot_other.id)]})
        self.assertNotIn(self.lot_other, slot.lot_ids)

    def test_a6_delivery_date_and_interventions_count(self):
        slot = self._create_slot(lot_ids=[Command.set([self.lot.id])])
        self.assertEqual(slot.lot_ids, self.lot)
        self.assertEqual(self.lot.slots_count, 1)
        self.assertTrue(self.lot.is_delivery_date_visible)
        self.assertTrue(self.lot.delivery_date)
        self.assertEqual(self.lot.delivery_date, self.picking.date_done)
        # Clearing the delivery date on a delivered lot is refused
        with self.assertRaises(UserError):
            self.lot.write({"delivery_date": False})
        # Setting a date on an undelivered lot is refused
        with self.assertRaises(UserError):
            self.undelivered.write({"delivery_date": datetime.utcnow()})
        self.assertFalse(self.undelivered.delivery_date)
        action = self.lot.action_view_slots()
        self.assertEqual(action["res_model"], "planning.slot")
        self.assertEqual(action.get("res_id"), slot.id)

    def test_a6_settings_onchanges(self):
        settings = self.env["res.config.settings"].create({})
        settings.group_stock_production_lot = False
        settings._onchange_group_stock_production_lot()
        self.assertFalse(settings.group_field_service_allow_equipment)
        settings.group_field_service_allow_equipment = True
        settings._onchange_group_field_service_allow_equipment()  # toggle on
        self.assertTrue(settings.group_stock_production_lot)
