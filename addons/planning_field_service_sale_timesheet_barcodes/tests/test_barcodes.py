# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, timedelta

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestFieldServiceBarcodes(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.customer = cls.env["res.partner"].create({"name": "Harborview Annex"})
        cls.product = cls.env["product.product"].create(
            {
                "name": "HEPA Filter Cartridge",
                "type": "consu",
                "is_storable": True,
                "barcode": "FSM-FILTER-001",
                "list_price": 20.0,
                "sale_ok": True,
            }
        )
        pack_uom = cls.env["uom.uom"].create(
            {
                "name": "Filter Pack of 6",
                "relative_factor": 6.0,
                "relative_uom_id": cls.product.uom_id.id,
            }
        )
        cls.packaging = cls.env["product.uom"].create(
            {
                "product_id": cls.product.id,
                "uom_id": pack_uom.id,
                "barcode": "FSM-PACK6-001",
                "company_id": cls.company.id,
            }
        )

    def _create_slot(self, state="3_in_progress"):
        start = datetime.combine(datetime.utcnow().date(), datetime.min.time()) + timedelta(
            days=1, hours=11
        )
        slot = self.env["planning.slot"].create(
            {
                "partner_id": self.customer.id,
                "start_datetime": start,
                "end_datetime": start + timedelta(hours=2),
                "allocated_hours": 2.0,
                "company_id": self.company.id,
            }
        )
        if state != "1_draft":
            slot.write({"state": state})
        return slot

    def _create_customer(self, name="Harborview Annex"):
        return self.env["res.partner"].create({"name": name})

    def test_a9_scan_product_and_packaging_increments(self):
        slot = self._create_slot()
        res = slot.action_fsm_add_product_from_barcode("FSM-FILTER-001")
        self.assertEqual(res["quantity"], 1.0)
        self.assertIn("subtotal", res)
        res2 = slot.action_fsm_add_product_from_barcode("FSM-PACK6-001")
        self.assertEqual(res2["quantity"], 7.0)
        line = slot._get_fsm_material_lines([self.product.id])
        self.assertEqual(sum(line.mapped("product_uom_qty")), 7.0)

    def test_a9_unknown_barcode_warns_without_raising(self):
        slot = self._create_slot()
        res = slot.action_fsm_add_product_from_barcode("NO-SUCH-BARCODE")
        self.assertEqual(res["type"], "ir.actions.client")
        self.assertEqual(res["tag"], "display_notification")
        self.assertEqual(res["params"]["type"], "warning")
        self.assertIn("NO-SUCH-BARCODE", res["params"]["message"])

    def test_a9_draft_slot_not_editable(self):
        slot = self._create_slot(state="1_draft")
        viewer = self.env["res.users"].create(
            {
                "name": "FSM Barcode Viewer",
                "login": "fsm_barcode_viewer",
                "company_id": self.company.id,
                "company_ids": [(6, 0, [self.company.id])],
                "group_ids": [
                    (
                        6,
                        0,
                        [
                            self.env.ref("base.group_user").id,
                            self.env.ref("planning.group_planning_user").id,
                        ],
                    )
                ],
            }
        )
        res = slot.with_user(viewer).action_fsm_add_product_from_barcode("FSM-FILTER-001")
        # A non-manager cannot scan materials into a draft shift.
        self.assertEqual(res.get("type"), "ir.actions.client")
        self.assertIn("cannot be modified", res["params"]["message"])
        self.assertFalse(slot._get_fsm_material_lines())

    # ------------------------------------------------------------------
    # R32 / A26 — barcode scanning coverage in the field-service catalog
    # ------------------------------------------------------------------
    def test_a26_product_and_packaging_barcodes(self):
        slot = self._create_slot()
        res = slot.action_fsm_add_product_from_barcode("FSM-FILTER-001")
        self.assertEqual(res["quantity"], 1.0)
        pack_res = slot.action_fsm_add_product_from_barcode("FSM-PACK6-001")
        self.assertEqual(pack_res["added_quantity"], 6.0)
        self.assertEqual(pack_res["quantity"], 7.0)
        line = slot._get_fsm_material_lines([self.product.id])
        self.assertEqual(sum(line.mapped("product_uom_qty")), 7.0)

    def test_a26_unmatched_barcode_warns_and_adds_nothing(self):
        slot = self._create_slot()
        before = len(slot._get_fsm_material_lines())
        res = slot.action_fsm_add_product_from_barcode("UNKNOWN-CODE-R32")
        self.assertEqual(res["tag"], "display_notification")
        self.assertEqual(res["params"]["type"], "warning")
        self.assertIn("UNKNOWN-CODE-R32", res["params"]["message"])
        self.assertEqual(len(slot._get_fsm_material_lines()), before)

    def test_a26_locked_order_warns_and_changes_nothing(self):
        slot = self._create_slot()
        slot.action_fsm_add_product_from_barcode("FSM-FILTER-001")
        order = slot._get_fsm_sale_order()
        order.locked = True
        res = slot.action_fsm_add_product_from_barcode("FSM-FILTER-001")
        self.assertEqual(res["tag"], "display_notification")
        self.assertEqual(res["params"]["type"], "warning")
        line = slot._get_fsm_material_lines([self.product.id])
        self.assertEqual(sum(line.mapped("product_uom_qty")), 1.0)

    def test_a26_section_aware_scan(self):
        slot = self._create_slot()
        # First scan creates the outside-section line (default sequence 10)
        slot.action_fsm_add_product_from_barcode("FSM-FILTER-001")
        order = slot._get_fsm_sale_order()
        outside_line = order.order_line.filtered(
            lambda line: not line.display_type and line.product_id == self.product
        )
        section = self.env["sale.order.line"].create(
            {
                "order_id": order.id,
                "display_type": "line_section",
                "name": "Section R32",
                "sequence": 20,
            }
        )
        section_line = self.env["sale.order.line"].create(
            {
                "order_id": order.id,
                "product_id": self.product.id,
                "product_uom_qty": 3.0,
                "planning_slot_id": slot.id,
                "sequence": 21,
            }
        )
        # Scan inside the section: only the section line increases
        res = slot.action_fsm_add_product_from_barcode("FSM-FILTER-001", section.id)
        self.assertEqual(res["line_id"], section_line.id)
        self.assertEqual(section_line.product_uom_qty, 4.0)
        self.assertEqual(outside_line.product_uom_qty, 1.0)
        # Scan outside any section: the outside line increases, section line untouched
        slot.action_fsm_add_product_from_barcode("FSM-FILTER-001")
        self.assertEqual(outside_line.product_uom_qty, 2.0)
        self.assertEqual(section_line.product_uom_qty, 4.0)

    def test_a26_tracked_product_opens_wizard(self):
        if "field.service.stock.tracking" not in self.env:
            self.skipTest("Stock tracking wizard is not installed in this test bundle")
        tracked = self.env["product.product"].create(
            {
                "name": "Tracked Sensor R32",
                "type": "consu",
                "is_storable": True,
                "tracking": "serial",
                "barcode": "FSM-TRACKED-R32",
                "list_price": 30.0,
                "sale_ok": True,
            }
        )
        slot = self._create_slot()
        res = slot.action_fsm_add_product_from_barcode("FSM-TRACKED-R32")
        self.assertEqual(res.get("res_model"), "field.service.stock.tracking")
        self.assertEqual(
            self.env["field.service.stock.tracking"].browse(res["res_id"]).product_id,
            tracked,
        )

    def test_a26_scan_adds_command_line_after_section(self):
        slot = self._create_slot()
        order = slot._ensure_fsm_sale_order()
        section = self.env["sale.order.line"].create(
            {
                "order_id": order.id,
                "display_type": "line_section",
                "name": "Empty Section R32",
                "sequence": 20,
            }
        )
        res = slot.action_fsm_add_product_from_barcode("FSM-FILTER-001", section.id)
        self.assertTrue(res.get("line_id"))
        new_line = self.env["sale.order.line"].browse(res["line_id"])
        self.assertEqual(new_line.product_id, self.product)
        self.assertEqual(new_line.product_uom_qty, 1.0)
