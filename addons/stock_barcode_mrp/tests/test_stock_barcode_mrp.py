# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import json

from odoo import Command
from odoo.addons.stock_barcode_mrp import restore_barcode_operation_types
from odoo.exceptions import AccessError, UserError
from odoo.tests.common import HttpCase, tagged

WAVE_E3B_BRIDGES = (
    "stock_barcode_fleet",
    "stock_barcode_mrp",
    "stock_barcode_mrp_subcontracting",
    "stock_barcode_product_expiry",
    "stock_barcode_quality_control",
    "stock_barcode_quality_mrp",
)
EXCLUDED_MODULES = (
    "stock_barcode_barcodelookup",
    "stock_barcode_barcodelookup_product_expiry",
    "product_barcodelookup",
    "pricer",
    "stock_pricer",
    "pos_pricer",
    "mrp_iot",
    "quality_iot",
    "quality_control_iot",
)


@tagged("post_install", "-at_install")
class TestStockBarcodeMrpBridge(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.company.id)], limit=1
        )
        cls.manu_type = cls.warehouse.manu_type_id
        cls.manu_type.barcode = "WH-MANU-OP-01"
        cls.stock_loc = cls.warehouse.lot_stock_id

        cls.comp_u = cls.env["product.product"].create(
            {
                "barcode": "8901009900011",
                "default_code": "TST-CMPU",
                "is_storable": True,
                "name": "Test Untracked Bolt",
                "type": "consu",
            }
        )
        cls.comp_t = cls.env["product.product"].create(
            {
                "barcode": "8901009900028",
                "default_code": "TST-CMPT",
                "is_storable": True,
                "name": "Test Tracked Bearing",
                "tracking": "lot",
                "type": "consu",
            }
        )
        cls.comp_m = cls.env["product.product"].create(
            {
                "barcode": "8901009900035",
                "default_code": "TST-CMPM",
                "is_storable": True,
                "name": "Test Manual Washer",
                "type": "consu",
            }
        )
        cls.byproduct = cls.env["product.product"].create(
            {
                "barcode": "8901009900042",
                "default_code": "TST-BYP",
                "is_storable": True,
                "name": "Test Metal Shaving",
                "tracking": "lot",
                "type": "consu",
            }
        )
        cls.finished = cls.env["product.product"].create(
            {
                "barcode": "8901009900059",
                "default_code": "TST-FIN",
                "is_storable": True,
                "name": "Test Gear Assembly",
                "tracking": "serial",
                "type": "consu",
            }
        )
        cls.lot_bearing = cls.env["stock.lot"].create(
            {"company_id": cls.company.id, "name": "LOT-BRG-01", "product_id": cls.comp_t.id}
        )
        cls.env["stock.quant"]._update_available_quantity(cls.comp_u, cls.stock_loc, 100.0)
        cls.env["stock.quant"]._update_available_quantity(
            cls.comp_t, cls.stock_loc, 100.0, lot_id=cls.lot_bearing
        )
        cls.env["stock.quant"]._update_available_quantity(cls.comp_m, cls.stock_loc, 100.0)

        cls.bom = cls.env["mrp.bom"].create(
            {
                "bom_line_ids": [
                    Command.create({"product_id": cls.comp_u.id, "product_qty": 2.0}),
                    Command.create({"product_id": cls.comp_t.id, "product_qty": 1.0}),
                    Command.create({"product_id": cls.comp_m.id, "product_qty": 1.0}),
                ],
                "byproduct_ids": [
                    Command.create({"product_id": cls.byproduct.id, "product_qty": 1.0}),
                ],
                "company_id": cls.company.id,
                "product_qty": 1.0,
                "product_tmpl_id": cls.finished.product_tmpl_id.id,
                "type": "normal",
            }
        )

    def _jsonrpc(self, route, params):
        resp = self.url_open(
            route,
            data=json.dumps({"id": 1, "jsonrpc": "2.0", "method": "call", "params": params}),
            headers={"Content-Type": "application/json"},
        )
        resp.raise_for_status()
        body = resp.json()
        self.assertNotIn("error", body, f"JSON-RPC error on {route}: {body.get('error')}")
        return body["result"]

    def _make_mo(self, qty=4.0, product=None, bom=None, assign=True):
        prod = product or self.finished
        vals = {
            "bom_id": (bom or self.bom).id if bom is not False else False,
            "company_id": self.company.id,
            "picking_type_id": self.manu_type.id,
            "product_id": prod.id,
            "product_qty": qty,
        }
        mo = self.env["mrp.production"].create(vals)
        mo.action_confirm()
        if assign:
            mo.action_assign()
        return mo

    def test_a1_auto_install_and_exclusions(self):
        mod_env = self.env["ir.module.module"].sudo()
        installed_recs = mod_env.search(
            [("name", "in", list(WAVE_E3B_BRIDGES)), ("state", "=", "installed")]
        )
        installed = set(installed_recs.mapped("name"))
        self.assertIn("stock_barcode_mrp", installed)
        # Non-application metadata check for every installed E3b bridge
        for rec in mod_env.search([("name", "in", list(installed))]):
            self.assertFalse(rec.application)
            self.assertTrue(rec.auto_install)
        bad = mod_env.search([("name", "in", list(EXCLUDED_MODULES)), ("state", "=", "installed")])
        self.assertFalse(bad.mapped("name"))

    def test_a3_operations_counter_scan_filter_and_save_endpoint(self):
        base_count = self.manu_type.count_mo_confirmed
        mo1 = self._make_mo(qty=2.0)
        mo2 = self._make_mo(qty=1.0)
        unavail = self.env["product.product"].create(
            {"is_storable": True, "name": "Out of Stock Part", "type": "consu"}
        )
        wait_bom = self.env["mrp.bom"].create(
            {
                "bom_line_ids": [Command.create({"product_id": unavail.id, "product_qty": 5.0})],
                "product_qty": 1.0,
                "product_tmpl_id": self.finished.product_tmpl_id.id,
            }
        )
        self._make_mo(qty=1.0, bom=wait_bom, assign=True)
        self.manu_type.invalidate_recordset(["count_mo_confirmed"])
        self.assertEqual(self.manu_type.count_mo_confirmed, base_count + 2)

        by_ref = self.env["mrp.production"].filter_on_barcode(mo1.name, self.manu_type.id)
        self.assertEqual(by_ref["production_ids"], [mo1.id])
        mo_model = self.env["mrp.production"]
        by_fin = mo_model.filter_on_barcode(self.finished.barcode, self.manu_type.id)
        self.assertTrue({mo1.id, mo2.id}.issubset(set(by_fin["production_ids"])))
        by_cmp = mo_model.filter_on_barcode(self.comp_u.barcode, self.manu_type.id)
        self.assertTrue({mo1.id, mo2.id}.issubset(set(by_cmp["production_ids"])))
        by_miss = self.env["mrp.production"].filter_on_barcode("UNKNOWN-XYZ-999", self.manu_type.id)
        self.assertIn("warning", by_miss)

        self.authenticate("admin", "admin")
        scan_mo = self._jsonrpc("/stock_barcode/scan_from_main_menu", {"barcode": mo1.name})
        self.assertEqual(scan_mo["action"]["params"]["model"], "mrp.production")
        self.assertEqual(scan_mo["action"]["params"]["res_id"], mo1.id)

        scan_op = self._jsonrpc("/stock_barcode/scan_from_main_menu", {"barcode": "WH-MANU-OP-01"})
        self.assertEqual(scan_op["action"]["params"]["model"], "mrp.production")
        self.assertFalse(scan_op["action"]["params"]["res_id"])
        self.assertEqual(scan_op["action"]["context"]["default_picking_type_id"], self.manu_type.id)
        self.assertEqual(scan_op["action"]["context"]["default_company_id"], self.company.id)

        saved = self._jsonrpc(
            "/stock_barcode_mrp/save_barcode_data",
            {
                "model_vals": [
                    [
                        "mrp.production",
                        0,
                        {
                            "bom_id": self.bom.id,
                            "picking_type_id": self.manu_type.id,
                            "product_id": self.finished.id,
                            "product_qty": 2.0,
                        },
                    ]
                ]
            },
        )
        self.assertTrue(saved["data"]["res_id"])
        self.assertEqual(saved["data"]["picking"]["state"], "confirmed")
        self.assertEqual(len(saved["data"]["lines"]), 3)
        self.assertEqual(len(saved["data"]["byproduct_lines"]), 1)

    def test_a4_proportional_scaling_mandatory_bypass_consumption_and_pack(self):
        self.manu_type.write(
            {"restrict_scan_product": False, "restrict_scan_tracking_number": "optional"}
        )
        mo = self._make_mo(qty=4.0)
        mv_m = mo.move_raw_ids.filtered(lambda m: m.product_id == self.comp_m)
        mv_m.move_line_ids[:1].write({"picked": True, "quantity": 3.0})

        out = mo.barcode_update_qty_producing(2.0)
        self.assertIn("finished_move_line_ids", out)
        mv_u = mo.move_raw_ids.filtered(lambda m: m.product_id == self.comp_u)
        mv_t = mo.move_raw_ids.filtered(lambda m: m.product_id == self.comp_t)
        mv_b = mo.move_byproduct_ids.filtered(lambda m: m.product_id == self.byproduct)
        self.assertAlmostEqual(mv_u.quantity, 4.0)
        self.assertAlmostEqual(mv_t.quantity, 2.0)
        self.assertAlmostEqual(mv_m.quantity, 3.0)
        self.assertAlmostEqual(mv_b.quantity, 2.0)

        # Mandatory tracking scan skips auto-fill on tracked raw component and guards consumption
        self.manu_type.write({"restrict_scan_tracking_number": "mandatory"})
        mo2 = self._make_mo(qty=2.0)
        mv2_t = mo2.move_raw_ids.filtered(lambda m: m.product_id == self.comp_t)
        mv2_t.move_line_ids.write({"picked": False, "quantity": 0.0})
        self.assertTrue(mv2_t.with_context(barcode_view=True)._should_bypass_set_qty_producing())
        mo2.barcode_update_qty_producing(2.0)
        self.assertAlmostEqual(mv2_t.quantity, 0.0)

        warn_wiz = self.env["mrp.consumption.warning"].create(
            {
                "mrp_consumption_warning_line_ids": [
                    Command.create(
                        {
                            "mrp_production_id": mo2.id,
                            "product_consumed_qty_uom": 0.0,
                            "product_expected_qty_uom": 2.0,
                            "product_id": self.comp_t.id,
                        }
                    )
                ],
                "mrp_production_ids": [Command.set([mo2.id])],
            }
        )
        with self.assertRaises(UserError) as ctx_err:
            warn_wiz.with_context(barcode_view=True).action_set_qty()
        self.assertIn(self.comp_t.name, str(ctx_err.exception))

        # Packing finished goods succeeds; packing cancelled MO fails
        self.manu_type.write({"restrict_scan_tracking_number": "optional"})
        packed = mo.action_put_in_pack()
        self.assertTrue(packed.get("package", {}).get("name"))
        mo2.action_cancel()
        with self.assertRaises(UserError):
            mo2.action_put_in_pack()

    def test_a5_serials_byproduct_lot_backorder_and_kit_explosion(self):
        mo = self._make_mo(qty=2.0)
        mo.set_lot_producing()
        self.assertEqual(len(mo.lot_producing_ids), 1)
        sn1 = mo.lot_producing_ids[0].name
        with self.assertRaises(UserError):
            mo.cb_save_mo_header({"lot_names": [sn1, sn1]})
        with self.assertRaises(UserError):
            mo.cb_save_mo_line(
                {"is_byproduct": True, "product_id": self.finished.id, "qty_done": 1.0}
            )

        byp_line = mo._get_stock_barcode_data()["data"]["byproduct_lines"][0]
        mo.action_generate_byproduct_lot(byp_line["id"])
        self.assertTrue(mo.move_byproduct_ids.move_line_ids.mapped("lot_id"))

        # Backorder wizard returns True under barcode_view
        plain = self.env["product.product"].create(
            {"is_storable": True, "name": "Test Plain Unit", "type": "consu"}
        )
        mo_bo = self._make_mo(qty=3.0, product=plain, bom=False)
        mo_bo.qty_producing = 1.0
        wiz = self.env["mrp.production.backorder"].create(
            {
                "mrp_production_backorder_line_ids": [
                    Command.create({"mrp_production_id": mo_bo.id, "to_backorder": True})
                ],
                "mrp_production_ids": [Command.set([mo_bo.id])],
            }
        )
        self.assertTrue(wiz.with_context(barcode_view=True).action_backorder())
        self.assertEqual(len(mo_bo.production_group_id.production_ids), 2)

        # Phantom kit explosion on outgoing transfer
        kit = self.env["product.product"].create(
            {"is_storable": True, "name": "Test Service Kit", "type": "consu"}
        )
        self.env["mrp.bom"].create(
            {
                "bom_line_ids": [
                    Command.create({"product_id": self.comp_u.id, "product_qty": 2.0}),
                    Command.create({"product_id": self.comp_m.id, "product_qty": 1.0}),
                ],
                "product_qty": 1.0,
                "product_tmpl_id": kit.product_tmpl_id.id,
                "type": "phantom",
            }
        )
        pick = self.env["stock.picking"].create(
            {
                "location_dest_id": self.warehouse.out_type_id.default_location_dest_id.id,
                "location_id": self.stock_loc.id,
                "move_ids": [
                    Command.create(
                        {
                            "location_dest_id": (
                                self.warehouse.out_type_id.default_location_dest_id.id
                            ),
                            "location_id": self.stock_loc.id,
                            "product_id": kit.id,
                            "product_uom_qty": 1.0,
                            "uom_id": kit.uom_id.id,
                        }
                    )
                ],
                "picking_type_id": self.warehouse.out_type_id.id,
            }
        )
        res = pick.cb_validate_transfer()
        self.assertEqual(res["status"], "kit_exploded")
        self.assertTrue(any(ln.get("is_kit_component") for ln in res["data"]["data"]["lines"]))

    def test_a6_command_sheet_pdf_rbac_and_barcode_read_acl(self):
        group_user = self.env.ref("base.group_user")
        group_barcode = self.env.ref("stock_barcode.group_barcode_user")
        group_stock = self.env.ref("stock.group_stock_user")
        group_mrp = self.env.ref("mrp.group_mrp_user")

        stock_only = self.env["res.users"].create(
            {
                "group_ids": [Command.set([group_user.id, group_stock.id, group_barcode.id])],
                "login": "barcode_nomrp_user",
                "name": "Stock Only Operator",
                "password": "barcode_nomrp_user",
            }
        )
        mrp_groups = [group_user.id, group_stock.id, group_barcode.id, group_mrp.id]
        self.env["res.users"].create(
            {
                "group_ids": [Command.set(mrp_groups)],
                "login": "barcode_mrp_user",
                "name": "MRP Operator",
                "password": "barcode_mrp_user",
            }
        )
        # Barcode user read-only ACL on mrp.production, mrp.bom, mrp.bom.line
        self.assertIsNotNone(self.env["mrp.production"].with_user(stock_only).search([], limit=1))
        self.assertIsNotNone(self.env["mrp.bom"].with_user(stock_only).search([], limit=1))
        self.assertIsNotNone(self.env["mrp.bom.line"].with_user(stock_only).search([], limit=1))
        with self.assertRaises(AccessError):
            self.env["mrp.bom"].with_user(stock_only).create(
                {"product_qty": 1.0, "product_tmpl_id": self.finished.product_tmpl_id.id}
            )

        url = (
            "/stock_barcode/print_inventory_commands"
            "?barcode_type=barcode_mrp_commands_and_operation_types"
        )
        self.authenticate("barcode_nomrp_user", "barcode_nomrp_user")
        denied = self.url_open(url)
        self.assertEqual(denied.status_code, 404)

        self.authenticate("barcode_mrp_user", "barcode_mrp_user")
        allowed = self.url_open(url)
        self.assertEqual(allowed.status_code, 200)
        self.assertTrue(allowed.content.startswith(b"%PDF-"))
        expected_codes = (
            b"OCDMENU",
            b"OCDDISC",
            b"OBTVALI",
            b"OCDCANC",
            b"OBTPRMO",
            b"OBTPRPL",
            b"OBTSCRA",
            b"WH-MANU-OP-01",
        )
        for code in expected_codes:
            self.assertIn(code, allowed.content)

    def test_a11_multicompany_isolation_and_uninstall_hook(self):
        company_b = self.env["res.company"].create({"name": "Barcode Co B"})
        wh_b = (
            self.env["stock.warehouse"]
            .sudo()
            .search([("company_id", "=", company_b.id)], limit=1)
        )
        wh_b.manu_type_id.sudo().barcode = "CO-B-MANU-99"
        prod_b = self.env["product.product"].sudo().create(
            {
                "company_id": company_b.id,
                "is_storable": True,
                "name": "Co B Exclusive",
                "type": "consu",
            }
        )
        self.env.user.write({"company_ids": [Command.set([self.company.id])]})
        self.authenticate("admin", "admin")
        scan_b = self._jsonrpc("/stock_barcode/scan_from_main_menu", {"barcode": "CO-B-MANU-99"})
        self.assertIn("warning", scan_b)

        found = self.env["mrp.production"].cb_search_mo_products(
            company_id=self.company.id, query="Co B Exclusive"
        )
        found_ids = [p["id"] for p in found]
        self.assertNotIn(prod_b.id, found_ids)

        restore_barcode_operation_types(self.env)
        act = self.env.ref("stock_barcode.stock_picking_type_action_kanban")
        self.assertNotIn("mrp_operation", act.domain)
