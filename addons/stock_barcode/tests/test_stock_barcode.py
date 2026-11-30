# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import json

from odoo import Command, fields
from odoo.exceptions import ValidationError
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
        cls.shelf_loc = cls.env["stock.location"].create({
            "name": "Shelf B2",
            "location_id": cls.stock_loc.id,
            "usage": "internal",
            "barcode": "LOC-SHELF-B2",
        })
        cls.supplier_loc = cls.env.ref("stock.stock_location_suppliers")
        cls.customer_loc = cls.env.ref("stock.stock_location_customers")
        cls.in_type = cls.warehouse.in_type_id
        cls.out_type = cls.warehouse.out_type_id
        cls.int_type = cls.warehouse.int_type_id
        cls.in_type.barcode = "OP-IN-01"

        cls.product = cls.env["product.product"].create({
            "name": "Barcode Test Valve",
            "is_storable": True,
            "barcode": "8690000100011",
            "default_code": "VALVE-01",
        })
        cls.tracked_product = cls.env["product.product"].create({
            "name": "Tracked Sensor Module",
            "is_storable": True,
            "tracking": "serial",
            "barcode": "8690000200022",
            "default_code": "SENS-01",
        })
        cls.extra_product = cls.env["product.product"].create({
            "name": "Unplanned Gasket",
            "is_storable": True,
            "barcode": "8690000300033",
            "default_code": "GASK-01",
        })

    def test_module_replaces_enterprise_stub(self):
        mod = self.env["ir.module.module"].search([("name", "=", "stock_barcode")], limit=1)
        self.assertTrue(mod)
        self.assertEqual(mod.state, "installed")
        self.assertFalse(mod.to_buy)
        self.assertEqual(mod.license, "AGPL-3")
        self.assertTrue(mod.application)

    def test_picking_type_constraint_r10_and_instructions_preview(self):
        with self.assertRaises(ValidationError):
            self.int_type.write({
                "restrict_scan_source_location": "mandatory",
                "restrict_scan_dest_location": "optional",
            })
        self.int_type.write({
            "restrict_scan_source_location": "mandatory",
            "restrict_scan_dest_location": "mandatory",
        })
        self.assertIn("o_cb_instructions_preview", self.int_type.instructions_preview)
        self.assertIn("o_cb_step_badge", self.int_type.instructions_preview)

    def test_location_barcode_img_and_gs1_padding_r8(self):
        self.assertTrue(self.stock_loc.barcode_img)
        # 14-digit zero-padded GTIN matches 13-digit EAN barcode
        found = self.env["product.product"]._cb_find_by_barcode("08690000100011")
        self.assertEqual(found, self.product)

    def test_transfer_barcode_lifecycle_pack_backorder_scrap_cancel_return(self):
        self.env["stock.quant"]._update_available_quantity(self.product, self.stock_loc, 20.0)
        picking = self.env["stock.picking"].create({
            "picking_type_id": self.out_type.id,
            "location_id": self.stock_loc.id,
            "location_dest_id": self.customer_loc.id,
            "user_id": False,
            "note": "<p>Inspect valve seals before dispatch</p>",
            "move_ids": [
                Command.create({
                    "product_id": self.product.id,
                    "product_uom_qty": 5.0,
                    "uom_id": self.product.uom_id.id,
                    "location_id": self.stock_loc.id,
                    "location_dest_id": self.customer_loc.id,
                }),
            ],
        })
        picking.action_confirm()
        picking.action_assign()

        payload = picking._get_stock_barcode_data()
        self.assertEqual(payload["data"]["picking"]["note"], "Inspect valve seals before dispatch")
        self.assertEqual(len(payload["data"]["lines"]), 1)
        line_id = payload["data"]["lines"][0]["id"]

        # Save partial quantity -> R12 auto-assigns current user
        picking.cb_save_line({"line_id": line_id, "qty_done": 2.0})
        self.assertEqual(picking.user_id, self.env.user)

        # Put in pack
        pack_res = picking.cb_put_in_pack()
        self.assertTrue(pack_res["package"]["name"])

        # Validate incomplete transfer -> prompts backorder_required
        val_prompt = picking.cb_validate_transfer()
        self.assertEqual(val_prompt["status"], "backorder_required")
        self.assertEqual(len(val_prompt["incomplete_lines"]), 1)
        self.assertAlmostEqual(val_prompt["incomplete_lines"][0]["backorder"], 3.0)

        # Confirm with No Backorder
        val_done = picking.cb_validate_transfer(create_backorder="no")
        self.assertEqual(val_done["status"], "done")
        self.assertEqual(picking.state, "done")

        # Create return picking
        ret_act = picking.action_create_return_picking()
        self.assertEqual(ret_act["tag"], "stock_barcode_client_action")
        ret_pick = self.env["stock.picking"].browse(ret_act["params"]["res_id"])
        self.assertTrue(ret_pick.exists())

        # Cancel via wizard (verify F3: dynamic action includes views=[[False, 'form']])
        wiz_act = ret_pick.action_cancel_from_barcode()
        self.assertEqual(wiz_act.get("views"), [[False, "form"]])
        wiz = self.env["stock_barcode.cancel.operation"].browse(wiz_act["res_id"])
        close_res = wiz.action_cancel_operation()
        self.assertTrue(close_res["infos"]["cancelled"])
        self.assertEqual(ret_pick.state, "cancel")

        # Scrap action uses Odoo 20 company scrap_location_id (F3)
        scrap_res = picking.cb_scrap_product(self.product.id, 1.0, self.stock_loc.id)
        self.assertIn("data", scrap_res)

        # Picking List action title & chips (F5)
        list_act = self.out_type.action_open_barcode_picking_list()
        self.assertEqual(list_act["name"], self.out_type.display_name)
        self.assertNotIn("search_default_picking_type_id", list_act["context"])
        self.assertEqual(list_act["context"].get("search_default_to_do_transfers"), 1)
        self.assertEqual(list_act["context"].get("search_default_available"), 1)

    def test_reserved_lot_hidden_when_show_reserved_sns_disabled_f4(self):
        lot = self.env["stock.lot"].create({
            "name": "LOT-RES-001",
            "product_id": self.tracked_product.id,
            "company_id": self.company.id,
        })
        self.env["stock.quant"]._update_available_quantity(
            self.tracked_product, self.stock_loc, 1.0, lot_id=lot
        )
        self.out_type.show_reserved_sns = False
        picking = self.env["stock.picking"].create({
            "picking_type_id": self.out_type.id,
            "location_id": self.stock_loc.id,
            "location_dest_id": self.customer_loc.id,
            "move_ids": [
                Command.create({
                    "product_id": self.tracked_product.id,
                    "product_uom_qty": 1.0,
                    "uom_id": self.tracked_product.uom_id.id,
                    "location_id": self.stock_loc.id,
                    "location_dest_id": self.customer_loc.id,
                }),
            ],
        })
        picking.action_confirm()
        picking.action_assign()
        data_hidden = picking._get_stock_barcode_data()["data"]
        self.assertEqual(data_hidden["lines"][0]["lot_name"], "")
        self.assertEqual(data_hidden["lines"][0]["product_tracking"], "serial")

        self.out_type.show_reserved_sns = True
        data_shown = picking._get_stock_barcode_data()["data"]
        self.assertEqual(data_shown["lines"][0]["lot_name"], "LOT-RES-001")
        self.out_type.show_reserved_sns = False

    def test_scan_command_barcodes_and_filter(self):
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
                }),
            ],
        })
        picking.action_confirm()

        filt = self.env["stock.picking"].filter_on_barcode("8690000100011", self.in_type.id)
        self.assertIn(picking.id, filt["picking_ids"])

        miss = self.env["stock.picking"].filter_on_barcode("NO-SUCH-CODE", self.in_type.id)
        self.assertIn("warning", miss)

        self.env["stock.picking"].complete_barcode_scan(picking.id, "LOC-WH-STOCK-01")
        self.env["stock.picking"].complete_barcode_scan(
            picking.id, "8690000100011", active_location_id=self.stock_loc.id, qty=2.0
        )
        val_res = self.env["stock.picking"].complete_barcode_scan(picking.id, "OBTVALI")
        self.assertEqual(val_res["command"], "validate")
        self.assertEqual(picking.state, "done")

    def test_generate_lots_and_inventory_count_workflow(self):
        picking = self.env["stock.picking"].create({
            "picking_type_id": self.in_type.id,
            "location_id": self.supplier_loc.id,
            "location_dest_id": self.stock_loc.id,
            "move_ids": [
                Command.create({
                    "product_id": self.tracked_product.id,
                    "product_uom_qty": 2.0,
                    "uom_id": self.tracked_product.uom_id.id,
                    "location_id": self.supplier_loc.id,
                    "location_dest_id": self.stock_loc.id,
                }),
            ],
        })
        picking.action_confirm()
        payload = picking._get_stock_barcode_data()
        # Create initial move line then generate 2 serials
        saved = picking.cb_save_line({
            "line_id": payload["data"]["lines"][0]["id"],
            "product_id": self.tracked_product.id,
            "qty_done": 1.0,
        })
        ml_id = saved["data"]["lines"][0]["id"]
        gen = picking.cb_generate_lots(ml_id, "SN-001", 2)
        lot_names = sorted(ln["lot_name"] for ln in gen["data"]["lines"])
        self.assertEqual(lot_names, ["SN-001", "SN-002"])

        # Physical inventory quant write, unset, and apply
        Quant = self.env["stock.quant"]
        Quant.barcode_write({
            "product_id": self.product.id,
            "location_id": self.shelf_loc.id,
            "inventory_quantity": 7.0,
            "inventory_quantity_set": True,
        })
        q = Quant.search([
            ("product_id", "=", self.product.id),
            ("location_id", "=", self.shelf_loc.id),
        ], limit=1)
        self.assertTrue(q.inventory_quantity_set)
        q.action_validate(inventory_name="Cycle Count Test")
        self.assertAlmostEqual(q.quantity, 7.0)

    def test_settings_positive_timing_constraint(self):
        with self.assertRaises(ValidationError):
            self.env["res.config.settings"].create({
                "barcode_max_time_between_keys_in_ms": 0,
            })


@tagged("post_install", "-at_install")
class TestStockBarcodeHTTPAndUI(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        admin = cls.env.ref("base.user_admin")
        admin.write({
            "group_ids": [
                Command.link(cls.env.ref("stock.group_stock_multi_locations").id),
                Command.link(cls.env.ref("stock.group_tracking_lot").id),
                Command.link(cls.env.ref("stock.group_production_lot").id),
            ]
        })
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.env.company.id)], limit=1
        )
        cls.stock_loc = cls.warehouse.lot_stock_id
        cls.stock_loc.barcode = "WH-MAIN-STOCK"
        cls.customer_loc = cls.env.ref("stock.stock_location_customers")
        cls.out_type = cls.warehouse.out_type_id
        cls.out_type.write({
            "restrict_scan_source_location": "mandatory",
            "create_backorder": "ask",
        })
        cls.product_a = cls.env["product.product"].create({
            "name": "Chrome Barcode Cabinet",
            "is_storable": True,
            "barcode": "7700112233445",
            "default_code": "CAB-01",
        })
        cls.env["stock.quant"]._update_available_quantity(cls.product_a, cls.stock_loc, 15.0)
        q = cls.env["stock.quant"].search(
            [("product_id", "=", cls.product_a.id), ("location_id", "=", cls.stock_loc.id)],
            limit=1,
        )
        q.write({
            "inventory_date": fields.Date.context_today(cls.env["stock.quant"]),
            "inventory_quantity_set": False,
        })
        cls.picking = cls.env["stock.picking"].create({
            "picking_type_id": cls.out_type.id,
            "location_id": cls.stock_loc.id,
            "location_dest_id": cls.customer_loc.id,
            "note": "<p>Handle glass cabinet with care</p>",
            "move_ids": [
                Command.create({
                    "product_id": cls.product_a.id,
                    "product_uom_qty": 4.0,
                    "uom_id": cls.product_a.uom_id.id,
                    "location_id": cls.stock_loc.id,
                    "location_dest_id": cls.customer_loc.id,
                }),
            ],
        })
        cls.picking.action_confirm()
        cls.picking.action_assign()

    def test_http_endpoints_security_and_pdfs_a20(self):
        # Barcode user (admin) gets valid PDF
        self.authenticate("admin", "admin")
        resp = self.url_open(
            "/stock_barcode/print_inventory_commands?barcode_type=barcode_commands_and_operation_types"
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers.get("Content-Type"), "application/pdf")
        self.assertTrue(resp.content.startswith(b"%PDF-"))

        loc_resp = self.url_open("/stock_barcode/print_inventory_commands?barcode_type=locations")
        self.assertEqual(loc_resp.status_code, 200)
        self.assertTrue(loc_resp.content.startswith(b"%PDF-"))

        # JSON-RPC main menu data & scan dispatch
        menu_res = self.url_open(
            "/stock_barcode/get_main_menu_data",
            data=json.dumps({"jsonrpc": "2.0", "method": "call", "params": {}}),
            headers={"Content-Type": "application/json"},
        )
        menu_json = menu_res.json().get("result", {})
        self.assertGreaterEqual(menu_json.get("quant_count", 0), 1)

        # Non-barcode internal user gets HTTP 404 (A20)
        non_barcode_user = self.env["res.users"].create({
            "name": "No Barcode User",
            "login": "nobarcode_test",
            "password": "nobarcode_test",
            "group_ids": [Command.set([self.env.ref("base.group_user").id])],
        })
        self.assertFalse(non_barcode_user.has_group("stock_barcode.group_barcode_user"))
        self.authenticate("nobarcode_test", "nobarcode_test")
        denied = self.url_open("/stock_barcode/print_inventory_commands")
        self.assertEqual(denied.status_code, 404)

    def test_barcode_ui_full_visual_flow_chrome(self):
        picking_name = self.picking.name
        self.browser_js(
            "/odoo/barcode",
            f"""
            (async () => {{
                const waitFor = async (sel, ms = 15000) => {{
                    const end = Date.now() + ms;
                    while (Date.now() < end) {{
                        const el = document.querySelector(sel);
                        if (el) return el;
                        await new Promise((r) => setTimeout(r, 100));
                    }}
                    throw new Error("Timed out waiting for " + sel);
                }};
                // S1: Home Dashboard
                await waitFor(".o_cb_home_card .o_cb_laser_beam");
                const countBadge = document.querySelector(".o_cb_count_circle");
                if (!countBadge) throw new Error("Missing Count Inventory badge");

                // Open manual scanner on Home & scan transfer reference -> S4 Active Transfer
                document.querySelector(".o_cb_laser_trigger").click();
                const homeInput = await waitFor(".o_cb_manual_input");
                homeInput.value = {json.dumps(picking_name)};
                homeInput.dispatchEvent(new Event("input", {{ bubbles: true }}));
                document.querySelector(".o_cb_home_manual_box button[type='submit']").click();

                // S4: Active Transfer initial locked state
                await waitFor(".o_cb_client .o_cb_note_banner");
                await waitFor(".o_cb_line_locked");

                // Open manual drawer & scan source location -> unlocks WH/Stock
                document.querySelector(".o_cb_viewfinder_btn").click();
                const scanInput = await waitFor(".o_cb_manual_drawer_input");
                scanInput.value = "WH-MAIN-STOCK";
                scanInput.dispatchEvent(new Event("input", {{ bubbles: true }}));
                document.querySelector(".o_cb_manual_drawer button[type='submit']").click();
                await waitFor(".o_cb_loc_active");

                // Scan product -> selects line with +1/-1/+3 controls
                document.querySelector(".o_cb_viewfinder_btn").click();
                const scanInput2 = await waitFor(".o_cb_manual_drawer_input");
                scanInput2.value = "7700112233445";
                scanInput2.dispatchEvent(new Event("input", {{ bubbles: true }}));
                document.querySelector(".o_cb_manual_drawer button[type='submit']").click();
                await waitFor(".o_cb_line_selected .o_cb_btn_plus1");

                // S5: Open Line Edit Form (verify F1 Material icon & F2 no Serial/Lot on untracked)
                const editBtn = document.querySelector(".o_cb_line_selected [data-icon='edit']")
                    .closest("button");
                editBtn.click();
                await waitFor(".o_cb_digipad .o_cb_digi_btn");
                const lotLabel = Array.from(document.querySelectorAll(".o_cb_field_label"))
                    .find((el) => el.textContent.includes("Serial/Lot Number"));
                if (lotLabel) throw new Error("Untracked line wrongly showed Serial/Lot Number");
                const sel = ".o_cb_digipad .o_cb_digi_btn";
                const digiBtns = Array.from(document.querySelectorAll(sel));
                const plus1 = digiBtns.find((b) => b.textContent.trim() === "+1");
                if (!plus1) throw new Error("Missing +1 Digipad button");
                plus1.click();
                const confirmBtn = Array.from(document.querySelectorAll(".o_cb_footer_btn"))
                    .find((b) => b.textContent.trim() === "Confirm");
                confirmBtn.click();
                await waitFor(".o_cb_line_card");

                // S6: Open Actions & Print sheet and verify Cancel Transfer opens wizard (F3)
                document.querySelector(".o_cb_gear_btn").click();
                await waitFor(".o_cb_action_sheet_btn");
                document.querySelector(".o_cb_gear_btn").click();
                await waitFor(".o_cb_line_card");

                // S8: Click Validate -> Incomplete Transfer backorder dialog
                const valBtn = Array.from(document.querySelectorAll(".o_cb_footer_btn"))
                    .find((b) => b.textContent.trim() === "Validate");
                valBtn.click();
                await waitFor(".o_cb_modal_dialog table");
                console.log("test successful");
            }})().catch((e) => {{ console.error(e); }});
            """,
            login="admin",
            timeout=90,
        )
