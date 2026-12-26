# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Wave R1 batch 046 MRP barcode bridge delta tests (R42-R44, A26)."""

from odoo import Command
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStockBarcodeMrpR1Delta(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.company.id)], limit=1
        )
        cls.manu_type = cls.warehouse.manu_type_id
        cls.stock_loc = cls.warehouse.lot_stock_id
        cls.finished = cls.env["product.product"].create({
            "name": "R1 Gear Box",
            "is_storable": True,
            "default_code": "R1-GEAR",
            "type": "consu",
        })
        cls.component = cls.env["product.product"].create({
            "name": "R1 Steel Bolt",
            "is_storable": True,
            "default_code": "R1-BOLT",
            "type": "consu",
        })
        cls.env["stock.quant"]._update_available_quantity(
            cls.component, cls.stock_loc, 100.0
        )
        cls.bom = cls.env["mrp.bom"].create({
            "bom_line_ids": [Command.create({"product_id": cls.component.id, "product_qty": 1.0})],
            "company_id": cls.company.id,
            "product_qty": 1.0,
            "product_tmpl_id": cls.finished.product_tmpl_id.id,
            "type": "normal",
        })

    def _make_mo(self, qty=2.0, product=None, bom=None, assign=True):
        prod = product or self.finished
        mo = self.env["mrp.production"].create({
            "bom_id": (bom or self.bom).id if bom is not False else False,
            "company_id": self.company.id,
            "picking_type_id": self.manu_type.id,
            "product_id": prod.id,
            "product_qty": qty,
        })
        mo.action_confirm()
        if assign:
            mo.action_assign()
        return mo

    # ------------------------------------------------------------------
    # A26 - Manufacturing barcode header package labels (R42)
    # ------------------------------------------------------------------

    def test_a26_header_package_labels_deduplicated(self):
        mo = self._make_mo(qty=3.0)
        # No packed lines -> labels empty.
        payload = mo._get_stock_barcode_data()["data"]
        self.assertEqual(payload["picking"]["result_packages"], [])

        finished_lines = mo.finished_move_line_ids
        self.assertTrue(finished_lines)
        pkg_a = self.env["stock.package"].create({"name": "R1-LBL-A"})
        pkg_b = self.env["stock.package"].create({"name": "R1-LBL-B"})
        # Two lines into the same destination package, one into another, one unpacked.
        lines = finished_lines
        while len(lines) < 4:
            lines |= self.env["stock.move.line"].create({
                "move_id": finished_lines[0].move_id.id,
                "picking_id": False,
                "product_id": self.finished.id,
                "quantity": 1.0,
                "uom_id": self.finished.uom_id.id,
                "location_id": mo.production_location_id.id,
                "location_dest_id": mo.location_dest_id.id,
                "production_id": mo.id,
            })
        lines[0].result_package_id = pkg_a
        lines[1].result_package_id = pkg_a
        lines[2].result_package_id = pkg_b
        labels = mo._get_stock_barcode_data()["data"]["picking"]["result_packages"]
        names = [lbl["name"] for lbl in labels]
        self.assertEqual(names, ["R1-LBL-A", "R1-LBL-B", "No Package"])
        self.assertEqual(len(names), len(set(names)))
        # Packed-only lines yield no No Package label.
        lines[3].result_package_id = pkg_b
        labels = mo._get_stock_barcode_data()["data"]["picking"]["result_packages"]
        self.assertEqual([lbl["name"] for lbl in labels], ["R1-LBL-A", "R1-LBL-B"])

    # ------------------------------------------------------------------
    # A26 - Scrap of a done manufacturing order takes its finished location (R43)
    # ------------------------------------------------------------------

    def test_a26_scrap_done_mo_uses_destination_location(self):
        shelf = self.env["stock.location"].create({
            "name": "R1 Finished Shelf",
            "location_id": self.stock_loc.id,
            "usage": "internal",
        })
        mo = self._make_mo(qty=1.0)
        mo.location_dest_id = shelf
        mo.qty_producing = 1.0
        mo.button_mark_done()
        mo.invalidate_recordset()
        self.assertEqual(mo.state, "done")
        # Scrap context for a done order pre-fills the order's destination location.
        ctx = mo._cb_get_scrap_context()
        self.assertEqual(ctx["default_location_id"], shelf.id)
        self.assertTrue(mo._get_stock_barcode_data()["data"]["picking"]["can_scrap"])
        # Scrapping the finished product records the scrap from the destination shelf.
        mo.cb_scrap_mo_product(self.finished.id, 1.0)
        scrap_move = self.env["stock.move"].search(
            [("origin", "=", mo.name), ("is_scrap", "=", True)], limit=1
        )
        self.assertTrue(scrap_move)
        self.assertEqual(scrap_move.location_id, shelf)
        self.assertEqual(scrap_move.location_dest_id, self.company.scrap_location_id)
        self.assertAlmostEqual(scrap_move.quantity, 1.0)
        self.assertEqual(scrap_move.state, "done")

        # Non-done order scrap uses the working location.
        mo2 = self._make_mo(qty=1.0)
        ctx2 = mo2._cb_get_scrap_context()
        self.assertEqual(ctx2["default_location_id"], mo2.location_src_id.id)
        self.assertTrue(mo2._get_stock_barcode_data()["data"]["picking"]["can_scrap"])

    # ------------------------------------------------------------------
    # A26 - Backorder auto-print stays in barcode (R44)
    # ------------------------------------------------------------------

    def test_a26_backorder_multi_print_and_plain_return(self):
        # Plain product (no BoM) so the MO can be partially produced without components.
        plain = self.env["product.product"].create({
            "name": "R1 Plain Unit",
            "is_storable": True,
            "type": "consu",
        })
        # Auto-print configured on the operation type -> multi-print result.
        self.manu_type.write({
            "auto_print_done_mrp_product_labels": True,
            "mrp_product_label_to_print": "pdf",
            "create_backorder": "ask",
        })
        mo = self._make_mo(qty=3.0, product=plain, bom=False)
        mo.qty_producing = 1.0
        wiz = self.env["mrp.production.backorder"].create({
            "mrp_production_backorder_line_ids": [
                Command.create({"mrp_production_id": mo.id, "to_backorder": True})
            ],
            "mrp_production_ids": [Command.set([mo.id])],
        })
        res = wiz.with_context(barcode_view=True).action_backorder()
        self.assertIsInstance(res, dict)
        self.assertEqual(res["tag"], "do_multi_print")
        self.assertTrue(res["params"]["reports"])
        self.assertEqual(
            res["params"]["anotherAction"], {"type": "ir.actions.act_window_close"}
        )

        # Without the barcode context the base result keeps its own alternate action.
        mo_base = self._make_mo(qty=3.0, product=plain, bom=False)
        mo_base.qty_producing = 1.0
        wiz_base = self.env["mrp.production.backorder"].create({
            "mrp_production_backorder_line_ids": [
                Command.create({"mrp_production_id": mo_base.id, "to_backorder": True})
            ],
            "mrp_production_ids": [Command.set([mo_base.id])],
        })
        base_res = wiz_base.action_backorder()
        self.assertEqual(base_res["tag"], "do_multi_print")
        self.assertNotEqual(
            base_res["params"].get("anotherAction"),
            {"type": "ir.actions.act_window_close"},
        )

        # With auto-print off the base result is plain -> barcode returns plain True.
        self.manu_type.write({"auto_print_done_mrp_product_labels": False})
        mo_plain = self._make_mo(qty=3.0, product=plain, bom=False)
        mo_plain.qty_producing = 1.0
        wiz_plain = self.env["mrp.production.backorder"].create({
            "mrp_production_backorder_line_ids": [
                Command.create({"mrp_production_id": mo_plain.id, "to_backorder": True})
            ],
            "mrp_production_ids": [Command.set([mo_plain.id])],
        })
        plain_res = wiz_plain.with_context(barcode_view=True).action_backorder()
        self.assertTrue(plain_res)
        self.assertNotIsInstance(plain_res, dict)
        self.assertEqual(len(mo_plain.production_group_id.production_ids), 2)
