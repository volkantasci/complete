# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.tests import HttpCase, TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStockBarcode(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.company.id)], limit=1
        )
        cls.stock_loc = cls.warehouse.lot_stock_id
        cls.stock_loc.barcode = "LOC-WH-STOCK-01"
        cls.supplier_loc = cls.env.ref("stock.stock_location_suppliers")
        cls.in_type = cls.warehouse.in_type_id

        cls.product = cls.env["product.product"].create({
            "name": "Barcode Test Valve",
            "is_storable": True,
            "barcode": "8690000100011",
            "default_code": "VALVE-01",
        })
        cls.env["product.barcode"].create({
            "name": "8690000100099",
            "product_id": cls.product.id,
        })

    def test_module_replaces_enterprise_stub(self):
        mod = self.env["ir.module.module"].search([("name", "=", "stock_barcode")], limit=1)
        self.assertTrue(mod)
        self.assertEqual(mod.state, "installed")
        self.assertFalse(mod.to_buy)
        self.assertEqual(mod.license, "AGPL-3")
        self.assertTrue(mod.application)

    def test_scan_location_product_multi_barcode_and_validate_command(self):
        picking = self.env["stock.picking"].create({
            "picking_type_id": self.in_type.id,
            "location_id": self.supplier_loc.id,
            "location_dest_id": self.stock_loc.id,
            "move_ids": [
                Command.create({
                    "product_id": self.product.id,
                    "product_uom_qty": 2.0,
                    "uom_id": self.product.uom_id.id,
                    "location_id": self.supplier_loc.id,
                    "location_dest_id": self.stock_loc.id,
                })
            ],
        })
        picking.action_confirm()

        # Scan location barcode
        loc_res = self.env["stock.picking"].complete_barcode_scan(picking.id, "LOC-WH-STOCK-01")
        self.assertEqual(loc_res["matched_kind"], "location")
        self.assertEqual(loc_res["active_location_id"], self.stock_loc.id)

        # Scan main barcode (+1) and secondary multi-barcode (+1) -> total 2
        res1 = self.env["stock.picking"].complete_barcode_scan(
            picking.id, "8690000100011", active_location_id=self.stock_loc.id
        )
        self.assertEqual(res1["matched_kind"], "product")
        self.assertAlmostEqual(res1["picking"]["total_done"], 1.0)

        res2 = self.env["stock.picking"].complete_barcode_scan(
            picking.id, "8690000100099", active_location_id=self.stock_loc.id
        )
        self.assertEqual(res2["matched_kind"], "product")
        self.assertAlmostEqual(res2["picking"]["total_done"], 2.0)

        # Validate via command barcode O-CMD.VALIDATE
        val_res = self.env["stock.picking"].complete_barcode_scan(picking.id, "O-CMD.VALIDATE")
        self.assertEqual(val_res["matched_kind"], "command")
        self.assertEqual(picking.state, "done")

        # Audit log captured all 4 scans
        logs = self.env["complete.barcode.scan.log"].search([("picking_id", "=", picking.id)])
        self.assertEqual(len(logs), 4)

    def test_inventory_count_scan_and_apply(self):
        Quant = self.env["stock.quant"]
        res = Quant.complete_barcode_inventory_scan("LOC-WH-STOCK-01")
        self.assertEqual(res["inventory"]["active_location_id"], self.stock_loc.id)

        res = Quant.complete_barcode_inventory_scan("8690000100011", self.stock_loc.id, 5.0)
        self.assertEqual(res["status"], "success")

        apply_res = Quant.complete_barcode_inventory_apply(self.stock_loc.id)
        self.assertEqual(apply_res["status"], "success")
        on_hand = sum(
            Quant.search([
                ("product_id", "=", self.product.id),
                ("location_id", "=", self.stock_loc.id),
            ]).mapped("quantity")
        )
        self.assertGreaterEqual(on_hand, 5.0)


@tagged("post_install", "-at_install")
class TestStockBarcodeUI(HttpCase):
    def test_barcode_dashboard_renders_in_chrome(self):
        self.browser_js(
            "/odoo/barcode",
            """
            (async () => {
                const waitFor = async (sel, ms = 15000) => {
                    const end = Date.now() + ms;
                    while (Date.now() < end) {
                        const el = document.querySelector(sel);
                        if (el) return el;
                        await new Promise((r) => setTimeout(r, 100));
                    }
                    throw new Error("Timed out waiting for " + sel);
                };
                await waitFor(".o_complete_barcode .o_complete_barcode_card");
                const input = document.querySelector(".o_complete_barcode_scan_form input");
                if (!input) throw new Error("Missing barcode scan input");
                console.log("test successful");
            })().catch((e) => { console.error(e); });
            """,
            login="admin",
            timeout=90,
        )
