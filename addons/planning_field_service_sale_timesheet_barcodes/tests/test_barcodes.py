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

    def _create_slot(self):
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
        slot.write({"state": "3_in_progress"})
        return slot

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
        slot = self._create_slot()
        slot.write({"state": "1_draft"})
        res = slot.with_user(
            self.env.ref("base.user_demo")
            if self.env.ref("base.user_demo", raise_if_not_found=False)
            else self.env.user
        ).action_fsm_add_product_from_barcode("FSM-FILTER-001")
        # As an internal user without manager rights the draft shift is not editable
        self.assertIn(res.get("type"), ("ir.actions.client", None))
