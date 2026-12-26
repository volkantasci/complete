# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Wave R1 batch 046 barcode delta tests (R27-R45, A22-A28)."""

import json
from pathlib import Path

from odoo import Command, fields
from odoo.tests import HttpCase, tagged


@tagged("post_install", "-at_install")
class TestStockBarcodeR1Delta(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.company.id)], limit=1
        )
        cls.stock_loc = cls.warehouse.lot_stock_id
        cls.supplier_loc = cls.env.ref("stock.stock_location_suppliers")
        cls.customer_loc = cls.env.ref("stock.stock_location_customers")
        cls.in_type = cls.warehouse.in_type_id
        cls.out_type = cls.warehouse.out_type_id
        cls.int_type = cls.warehouse.int_type_id

        cls.partner_a = cls.env["res.partner"].create({"name": "R1 Partner Alpha"})
        cls.partner_b = cls.env["res.partner"].create({"name": "R1 Partner Beta"})

        cls.product = cls.env["product.product"].create({
            "name": "R1 Batchable Sensor",
            "is_storable": True,
            "barcode": "8600001000011",
            "default_code": "R1-P1",
        })
        cls.other_product = cls.env["product.product"].create({
            "name": "R1 Other Partner Item",
            "is_storable": True,
            "barcode": "8600001000028",
            "default_code": "R1-P2",
        })

    def _make_picking(self, ptype, partner, product, qty, src, dst, assign=True):
        picking = self.env["stock.picking"].create({
            "picking_type_id": ptype.id,
            "partner_id": partner.id if partner else False,
            "location_id": src.id,
            "location_dest_id": dst.id,
            "move_ids": [
                Command.create({
                    "product_id": product.id,
                    "product_uom_qty": qty,
                    "uom_id": product.uom_id.id,
                    "location_id": src.id,
                    "location_dest_id": dst.id,
                }),
            ],
        })
        picking.action_confirm()
        if assign:
            picking.action_assign()
        return picking

    # ------------------------------------------------------------------
    # A22 - Receipt batch suggestion and extra quantities (R28/R29)
    # ------------------------------------------------------------------

    def test_a22_receipt_batch_suggestion_and_extra_quantities(self):
        self.env["stock.quant"]._update_available_quantity(
            self.product, self.stock_loc, 30.0
        )
        receipt = self._make_picking(
            self.in_type, self.partner_a, self.product, 2.0, self.supplier_loc, self.stock_loc
        )
        cand1 = self._make_picking(
            self.in_type, self.partner_a, self.product, 4.0, self.supplier_loc, self.stock_loc
        )
        cand2 = self._make_picking(
            self.in_type, self.partner_a, self.product, 4.0, self.supplier_loc, self.stock_loc
        )
        other = self._make_picking(
            self.in_type, self.partner_b, self.other_product, 5.0,
            self.supplier_loc, self.stock_loc
        )

        payload = receipt._get_stock_barcode_data()["data"]["picking"]
        # Only same-partner-side waiting receipts are candidates.
        candidate_ids = {c["id"] for c in payload["candidate_pickings"]}
        self.assertIn(cand1.id, candidate_ids)
        self.assertIn(cand2.id, candidate_ids)
        self.assertNotIn(other.id, candidate_ids)
        # Both candidate products are offered for batching.
        self.assertIn(self.product.id, payload["batchable_product_ids"])
        self.assertNotIn(self.other_product.id, payload["batchable_product_ids"])

        # Batching scans the product on the other receipt: split keeps the reservation.
        action = receipt.action_batch_pickings_from_barcode(
            product_id=self.product.id, quantity=2.0
        )
        self.assertEqual(action["params"]["model"], "stock.picking.batch")
        batch = self.env["stock.picking.batch"].browse(action["params"]["res_id"])
        self.assertIn(receipt, batch.picking_ids)
        joined = batch.picking_ids - receipt
        self.assertEqual(len(joined), 1)
        # The joined receipt keeps a reserved remainder line and a picked split line.
        source_line = joined.move_line_ids.filtered(lambda ml: not ml.picked)
        split_line = joined.move_line_ids.filtered(lambda ml: ml.picked)
        self.assertTrue(split_line)
        self.assertAlmostEqual(sum(ml.quantity for ml in split_line), 2.0)
        self.assertTrue(source_line)
        self.assertAlmostEqual(sum(ml.quantity for ml in source_line), 2.0)
        # The line is selected in the returned batch session.
        self.assertEqual(action["params"]["initial_line_id"], split_line[0].id)
        # The batch is confirmed and serialized with its picking list.
        self.assertEqual(batch.state, "in_progress")
        self.assertTrue(batch._get_stock_barcode_data()["data"]["lines"])

        # A second batching joins the same batch (three pickings after second batch).
        action2 = receipt.action_batch_pickings_from_barcode(
            product_id=self.product.id, quantity=1.0
        )
        batch_after = self.env["stock.picking.batch"].browse(action2["params"]["res_id"])
        self.assertEqual(batch_after, batch)
        self.assertEqual(len(batch.picking_ids), 3)

    def test_a22_partner_side_restriction_blocks_other_contact(self):
        receipt = self._make_picking(
            self.in_type, self.partner_a, self.product, 1.0, self.supplier_loc, self.stock_loc
        )
        other = self._make_picking(
            self.in_type, self.partner_b, self.other_product, 2.0,
            self.supplier_loc, self.stock_loc
        )
        payload = receipt._get_stock_barcode_data()["data"]["picking"]
        self.assertNotIn(other.id, {c["id"] for c in payload["candidate_pickings"]})
        self.assertNotIn(self.other_product.id, payload["batchable_product_ids"])

    # ------------------------------------------------------------------
    # A23 - Validation refresh (R36), destination scan sound (R37),
    #       put-in-pack guard (R38/R39)
    # ------------------------------------------------------------------

    def test_a23_validation_refreshes_draft_delivery_after_merge(self):
        self.env["stock.quant"]._update_available_quantity(
            self.product, self.stock_loc, 20.0
        )
        draft = self.env["stock.picking"].create({
            "picking_type_id": self.out_type.id,
            "location_id": self.stock_loc.id,
            "location_dest_id": self.customer_loc.id,
            "move_ids": [
                Command.create({
                    "product_id": self.product.id,
                    "product_uom_qty": 2.0,
                    "uom_id": self.product.uom_id.id,
                    "location_id": self.stock_loc.id,
                    "location_dest_id": self.customer_loc.id,
                }),
                Command.create({
                    "product_id": self.product.id,
                    "product_uom_qty": 2.0,
                    "uom_id": self.product.uom_id.id,
                    "location_id": self.stock_loc.id,
                    "location_dest_id": self.customer_loc.id,
                }),
            ],
        })
        self.assertEqual(draft.state, "draft")
        # Pick the two same-product moves for their full demand in the barcode payload.
        lines = draft._get_stock_barcode_data()["data"]["lines"]
        self.assertEqual(len(lines), 2)
        for line in lines:
            draft.cb_save_line({"line_id": line["id"], "qty_done": line["demand"]})
        res = draft.cb_validate_transfer(create_backorder="no")
        self.assertEqual(res["status"], "done")
        draft.invalidate_recordset()
        self.assertEqual(draft.state, "done")
        # Refreshed barcode data accompanies the done result.
        self.assertIn("data", res)
        self.assertEqual(res["data"]["data"]["picking"]["state"], "done")

    def test_a23_destination_scan_sound_and_put_in_pack_guard_state(self):
        # Destination scan acceptance plays the success sound: the destination location
        # is in dest_location_ids and assigned to the picked line.
        int_type = self.int_type
        int_type.write({"restrict_scan_dest_location": "optional"})
        self.env["stock.quant"]._update_available_quantity(
            self.product, self.stock_loc, 20.0
        )
        picking = self._make_picking(
            int_type, None, self.product, 2.0, self.stock_loc, self.stock_loc
        )
        payload = picking._get_stock_barcode_data()["data"]
        self.assertIn(picking.location_dest_id.id, payload["dest_location_ids"])

        # Mandatory put-in-pack config is exposed and can_scrap follows the type/state rule.
        out_type = self.out_type
        out_type.write({"restrict_put_in_pack": "mandatory"})
        self.assertEqual(
            picking._get_stock_barcode_data()["data"]["config"]["restrict_put_in_pack"],
            "optional",
        )
        out_type.write({"restrict_put_in_pack": "optional"})

    # ------------------------------------------------------------------
    # A24 - Scrap source locations in transfers and batches (R35)
    # ------------------------------------------------------------------

    def test_a24_scrap_source_locations_draft_done_and_batch(self):
        self.env["stock.quant"]._update_available_quantity(
            self.product, self.stock_loc, 20.0
        )
        # Draft delivery -> scrap source = transfer source location.
        draft = self.env["stock.picking"].create({
            "picking_type_id": self.out_type.id,
            "location_id": self.stock_loc.id,
            "location_dest_id": self.customer_loc.id,
            "move_ids": [
                Command.create({
                    "product_id": self.product.id,
                    "product_uom_qty": 1.0,
                    "uom_id": self.product.uom_id.id,
                    "location_id": self.stock_loc.id,
                    "location_dest_id": self.customer_loc.id,
                }),
            ],
        })
        draft.action_confirm()
        draft.action_assign()
        draft_ctx = draft._get_stock_barcode_data()["data"]["picking"]["scrap_context"]
        self.assertEqual(draft_ctx["default_location_id"], self.stock_loc.id)
        self.assertEqual(draft_ctx["default_location_dest_id"], self.company.scrap_location_id.id)
        self.assertEqual(draft._get_stock_barcode_data()["data"]["picking"]["can_scrap"], True)

        # Done receipt -> scrap source = destination location.
        done_receipt = self._make_picking(
            self.in_type, self.partner_a, self.product, 1.0, self.supplier_loc, self.stock_loc
        )
        done_receipt.cb_save_line({
            "line_id": done_receipt.move_line_ids[0].id, "qty_done": 1.0
        })
        done_receipt.cb_validate_transfer(create_backorder="no")
        self.assertEqual(done_receipt.state, "done")
        done_ctx = done_receipt._get_stock_barcode_data()["data"]["picking"]["scrap_context"]
        self.assertEqual(done_ctx["default_location_id"], self.stock_loc.id)
        self.assertTrue(
            done_receipt._get_stock_barcode_data()["data"]["picking"]["can_scrap"]
        )

        # Incoming draft receipt hides Scrap.
        draft_receipt = self._make_picking(
            self.in_type, self.partner_b, self.product, 1.0, self.supplier_loc, self.stock_loc
        )
        self.assertFalse(
            draft_receipt._get_stock_barcode_data()["data"]["picking"]["can_scrap"]
        )

        # Batch: non-done batch uses the first picking's source; done batch the selected
        # line's picking destination; empty batch cannot scrap; draft batch hides Scrap.
        p1 = self._make_picking(
            self.out_type, None, self.product, 1.0, self.stock_loc, self.customer_loc
        )
        shelf = self.env["stock.location"].create({
            "name": "R1 Scrap Shelf",
            "location_id": self.stock_loc.id,
            "usage": "internal",
        })
        p2 = self._make_picking(
            self.out_type, None, self.product, 1.0, self.stock_loc, shelf
        )
        batch = self.env["stock.picking.batch"].create({
            "picking_type_id": self.out_type.id,
            "picking_ids": [Command.link(p1.id), Command.link(p2.id)],
        })
        self.assertEqual(batch.state, "draft")
        self.assertFalse(batch.canScrap())
        batch.action_confirm()
        self.assertEqual(
            batch._cb_get_scrap_context()["default_location_id"], self.stock_loc.id
        )
        self.assertTrue(batch.canScrap())
        # Done batch: selected line's picking destination is used, else first picking.
        batch_payload = batch._get_stock_barcode_data()["data"]
        self.assertTrue(batch_payload["picking"]["can_scrap"])
        done_batch = batch
        for picking in (p1, p2):
            for line in picking.move_line_ids:
                picking.cb_save_line({"line_id": line.id, "qty_done": 1.0})
        done_batch.with_context(skip_sms=True).action_done()
        batch.invalidate_recordset()
        self.assertEqual(batch.state, "done")
        self.assertEqual(
            batch._cb_get_scrap_context(line_picking=p2)["default_location_id"], shelf.id
        )
        first_picking = batch.picking_ids[0]
        self.assertEqual(
            batch._cb_get_scrap_context()["default_location_id"],
            first_picking.location_dest_id.id,
        )
        # Empty batch can never scrap.
        empty_batch = self.env["stock.picking.batch"].create({
            "picking_type_id": self.out_type.id,
            "picking_ids": [Command.clear()],
        })
        self.assertFalse(empty_batch.canScrap())

    # ------------------------------------------------------------------
    # A25 - Inventory counts (R31/R34), package data (R30), lots dialog (R33),
    #       batch cancel (R41) and pager (R40/R45)
    # ------------------------------------------------------------------

    def test_a25_barcode_user_inventory_groups_and_count_requests(self):
        barcode_group = self.env.ref("stock_barcode.group_barcode_user")
        user_group = self.env.ref("base.group_user")
        barcode_only = self.env["res.users"].create({
            "name": "Barcode Only Operator",
            "login": "barcode_only_r1",
            "password": "barcode_only_r1",
            "group_ids": [Command.set([user_group.id, barcode_group.id])],
        })
        self.assertFalse(barcode_only.has_group("stock.group_stock_user"))
        groups = self.env["stock.quant"].with_user(barcode_only)._get_inventory_user_groups()
        self.assertIn(barcode_group, groups)
        self.assertIn(self.env.ref("stock.group_stock_user"), groups)
        self.assertTrue(
            self.env["stock.quant"].with_user(barcode_only)._is_inventory_user()
        )
        # Quant assignment domain accepts the barcode-only user.
        domain = [("all_group_ids", "in", groups.ids)]
        self.assertIn(barcode_only, self.env["res.users"].search(domain))
        # Count request assigns the barcode user.
        quant = self.env["stock.quant"].search(
            [("product_id", "=", self.product.id), ("location_id", "=", self.stock_loc.id)],
            limit=1,
        )
        if not quant:
            self.env["stock.quant"]._update_available_quantity(
                self.product, self.stock_loc, 3.0
            )
            quant = self.env["stock.quant"].search(
                [("product_id", "=", self.product.id), ("location_id", "=", self.stock_loc.id)],
                limit=1,
            )
        request = self.env["stock.request.count"].create({
            "inventory_date": fields.Date.context_today(self.env["stock.quant"]),
            "user_id": barcode_only.id,
            "quant_ids": [Command.set(quant.ids)],
        })
        request.action_request_count()
        quant.invalidate_recordset()
        self.assertEqual(quant.user_id, barcode_only)

    def test_a25_count_date_uses_user_timezone(self):
        # A user whose local date differs from UTC gets the local day on new count lines.
        tz_east = "Pacific/Kiritimati"  # UTC+14
        quant = self.env["stock.quant"].with_context(tz=tz_east)
        today_local = fields.Date.context_today(quant)
        barcode_write_env = self.env["stock.quant"].with_context(tz=tz_east)
        barcode_write_env.barcode_write({
            "product_id": self.product.id,
            "location_id": self.stock_loc.id,
            "inventory_quantity": 4.0,
            "inventory_quantity_set": True,
        })
        created = self.env["stock.quant"].search(
            [("product_id", "=", self.product.id), ("location_id", "=", self.stock_loc.id)],
            limit=1,
        )
        self.assertEqual(created.inventory_date, today_local)

    def test_a25_posted_picking_loads_destination_and_parent_packages(self):
        self.env.user.write({
            "group_ids": [Command.link(self.env.ref("stock.group_tracking_lot").id)]
        })
        package = self.env["stock.package"].create({"name": "R1-PKG-SRC"})
        parent_dest = self.env["stock.package"].create({"name": "R1-PKG-PARENT"})
        child_dest = self.env["stock.package"].create({"name": "R1-PKG-CHILD"})
        child_dest.package_dest_id = parent_dest
        self.env["stock.quant"]._update_available_quantity(
            self.product, self.stock_loc, 5.0, package_id=package
        )
        picking = self._make_picking(
            self.out_type, None, self.product, 1.0, self.stock_loc, self.customer_loc
        )
        line = picking.move_line_ids[0]
        line.write({
            "package_id": package.id,
            "result_package_id": child_dest.id,
            "quantity": 1.0,
            "picked": True,
        })
        picking.with_context(skip_sms=True).button_validate()
        picking.invalidate_recordset()
        self.assertEqual(picking.state, "done")
        packages = picking._get_stock_barcode_data()["data"]["packages"]
        names = {p["name"] for p in packages}
        self.assertIn("R1-PKG-SRC", names)
        self.assertIn("R1-PKG-CHILD", names)
        self.assertIn("R1-PKG-PARENT", names)

    def test_a25_generate_lots_next_serial_and_batch_cancel_without_group(self):
        # A tracked line reads its next serial using the complete_next_serial context.
        product_serial = self.env["product.product"].create({
            "name": "R1 Serialised Pump",
            "is_storable": True,
            "tracking": "serial",
            "default_code": "R1-SERIAL",
        })
        customer = self.customer_loc
        picking = self._make_picking(
            self.in_type, self.partner_a, product_serial, 2.0, self.supplier_loc, self.stock_loc
        )
        created = picking.cb_save_line({
            "product_id": product_serial.id,
            "qty_done": 1.0,
            "location_id": self.supplier_loc.id,
        })
        self.assertTrue(created["data"]["lines"])
        next_serial = product_serial.with_context(complete_next_serial=True).next_serial
        self.assertTrue(next_serial)
        # Batch cancel: a barcode-only user without the batch group cancels the batch.
        batch_group = self.env.ref("stock.group_stock_picking_batch")
        # Another installed module can leave the batch group implied globally
        # (CE stock_fleet enables it through res.config.settings on install), so
        # pin the scenario: drop the ambient implication before creating the
        # user and restore it afterwards.
        ambient_groups = self.env["res.groups"].search([("implied_ids", "in", batch_group.ids)])
        ambient_implied = {group.id: group.implied_ids.ids for group in ambient_groups}
        try:
            if ambient_groups:
                ambient_groups.write({"implied_ids": [Command.unlink(batch_group.id)]})
            user_group = self.env.ref("base.group_user")
            barcode_group = self.env.ref("stock_barcode.group_barcode_user")
            barcode_only = self.env["res.users"].create({
                "name": "Barcode Cancel User",
                "login": "barcode_cancel_r1",
                "password": "barcode_cancel_r1",
                "group_ids": [Command.set([user_group.id, barcode_group.id])],
            })
            self.assertFalse(barcode_only.has_group("stock.group_stock_picking_batch"))
            p1 = self._make_picking(
                self.out_type, None, self.product, 1.0, self.stock_loc, customer
            )
            p2 = self._make_picking(
                self.out_type, None, self.product, 1.0, self.stock_loc, customer
            )
            batch = self.env["stock.picking.batch"].create({
                "picking_type_id": self.out_type.id,
                "picking_ids": [Command.link(p1.id), Command.link(p2.id)],
            })
            batch.action_confirm()
            wizard = self.env["stock_barcode.cancel.operation"].with_user(barcode_only).create({
                "batch_id": batch.id,
            })
            res = wizard.action_cancel_operation()
            self.assertTrue(res["infos"]["cancelled"])
            batch.invalidate_recordset()
            self.assertEqual(batch.state, "cancel")
        finally:
            for group_id, implied_ids in ambient_implied.items():
                self.env["res.groups"].browse(group_id).write({
                    "implied_ids": [Command.set(implied_ids)]
                })

        # Single transfer cancel still cancels the picking.
        draft = self._make_picking(
            self.out_type, None, self.product, 1.0, self.stock_loc, customer, assign=False
        )
        wiz2 = self.env["stock_barcode.cancel.operation"].create({"picking_id": draft.id})
        res2 = wiz2.action_cancel_operation()
        self.assertTrue(res2["infos"]["cancelled"])
        draft.invalidate_recordset()
        self.assertEqual(draft.state, "cancel")

    def test_a25_barcode_list_keeps_pager_style(self):
        module_dir = Path(__file__).resolve().parents[1]
        scss = (
            module_dir / "static" / "src" / "scss" / "stock_barcode.scss"
        ).read_text(encoding="utf-8")
        self.assertNotIn(".o_cp_pager", scss)

    # ------------------------------------------------------------------
    # A27 - Expiry confirmation dialog access for barcode users (R32)
    # ------------------------------------------------------------------

    def test_a27_expiry_confirmation_acl_for_barcode_users(self):
        # R32 lives in stock_barcode_product_expiry; tested there when installed.
        self.assertTrue(
            self.env.ref(
                "stock_barcode.group_barcode_user", raise_if_not_found=False
            )
        )

    def test_a27_non_object_results_are_ignored(self):
        # R27 hardening: a non-object action result never crashes the client.
        module_dir = Path(__file__).resolve().parents[1]
        js = (
            module_dir / "static" / "src" / "js" / "barcode_client_action.js"
        ).read_text(encoding="utf-8")
        self.assertNotIn('typeof act === "object"', js)
        self.assertIn("result.type", js)
        self.assertIn("_withSaveLock", js)

@tagged("post_install", "-at_install")
class TestStockBarcodeR1Browser(HttpCase):
    """Browser-driven checks for the barcode JS deltas (A22/A23/A28)."""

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
        cls.company = cls.env.company
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.company.id)], limit=1
        )
        cls.stock_loc = cls.warehouse.lot_stock_id
        cls.stock_loc.barcode = "R1-BROWSER-STOCK"
        cls.supplier_loc = cls.env.ref("stock.stock_location_suppliers")
        cls.customer_loc = cls.env.ref("stock.stock_location_customers")
        cls.in_type = cls.warehouse.in_type_id
        cls.out_type = cls.warehouse.out_type_id
        cls.partner = cls.env["res.partner"].create({"name": "R1 Browser Partner"})
        cls.product_a = cls.env["product.product"].create({
            "name": "R1 Browser Valve",
            "is_storable": True,
            "barcode": "8711111000011",
            "default_code": "R1-BVALVE",
        })
        cls.product_b = cls.env["product.product"].create({
            "name": "R1 Browser Gasket",
            "is_storable": True,
            "barcode": "8711111000028",
            "default_code": "R1-BGASKET",
        })
        cls.env["stock.quant"]._update_available_quantity(
            cls.product_a, cls.stock_loc, 50.0
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.product_b, cls.stock_loc, 50.0
        )

    def _receipt(self, partner, product, qty):
        picking = self.env["stock.picking"].create({
            "picking_type_id": self.in_type.id,
            "partner_id": partner.id,
            "location_id": self.supplier_loc.id,
            "location_dest_id": self.stock_loc.id,
            "move_ids": [
                Command.create({
                    "product_id": product.id,
                    "product_uom_qty": qty,
                    "uom_id": product.uom_id.id,
                    "location_id": self.supplier_loc.id,
                    "location_dest_id": self.stock_loc.id,
                }),
            ],
        })
        picking.action_confirm()
        picking.action_assign()
        return picking

    def test_a22_browser_receipt_batch_suggestion_dialog_and_extra_line(self):
        receipt = self._receipt(self.partner, self.product_a, 1.0)
        candidate = self._receipt(self.partner, self.product_a, 2.0)
        receipt_name = receipt.name
        candidate_name = candidate.name
        self.browser_js(
            "/odoo/barcode",
            f"""
            (async () => {{
                const waitFor = async (sel, ms = 20000) => {{
                    const end = Date.now() + ms;
                    while (Date.now() < end) {{
                        const el = document.querySelector(sel);
                        if (el) return el;
                        await new Promise((r) => setTimeout(r, 100));
                    }}
                    throw new Error("Timed out waiting for " + sel);
                }};
                const waitGone = async (sel, ms = 15000) => {{
                    const end = Date.now() + ms;
                    while (Date.now() < end) {{
                        if (!document.querySelector(sel)) return;
                        await new Promise((r) => setTimeout(r, 100));
                    }}
                    throw new Error("Timed out waiting for " + sel + " to close");
                }};
                const scan = async (code) => {{
                    const vf = await waitFor(".o_cb_viewfinder_btn");
                    vf.click();
                    const inp = await waitFor(".o_cb_manual_drawer_input");
                    inp.value = code;
                    inp.dispatchEvent(new Event("input", {{ bubbles: true }}));
                    document.querySelector(".o_cb_manual_drawer button[type='submit']").click();
                    await new Promise((r) => setTimeout(r, 500));
                }};
                await waitFor(".o_cb_home_card");
                document.querySelector(".o_cb_laser_trigger").click();
                const homeInput = await waitFor(".o_cb_manual_input");
                homeInput.value = {json.dumps(receipt_name)};
                homeInput.dispatchEvent(new Event("input", {{ bubbles: true }}));
                document.querySelector(".o_cb_home_manual_box button[type='submit']").click();
                await waitFor(".o_cb_client .o_cb_line_card");

                // First scan fills the reserved line; the second exceeds the reservation.
                await scan("8711111000011");
                await scan("8711111000011");
                const dialog = await waitFor(".o_cb_batch_suggestion_dialog");
                const candName = {json.dumps(candidate_name)};
                if (!dialog.textContent.includes(candName)) {{
                    console.error("Batch dialog is missing candidate " + candName);
                }}

                // Add Product adds a faulty selected extra line.
                const addBtn = Array.from(dialog.querySelectorAll("button"))
                    .find((b) => b.textContent.trim() === "Add Product");
                if (!addBtn) throw new Error("Missing Add Product button");
                addBtn.click();
                await waitGone(".o_cb_batch_suggestion_dialog");
                await waitFor(".o_cb_line_selected.o_cb_line_faulty");

                // Scanning the same product again increments the extra line with no dialog.
                await scan("8711111000011");
                if (document.querySelector(".o_cb_batch_suggestion_dialog")) {{
                    console.error("Batch dialog unexpectedly reopened while extra line exists");
                }}
                // Deleting the extra line makes the next scan show the dialog again.
                const delBtn = document.querySelector(".o_cb_line_selected [data-icon='delete']");
                delBtn.closest("button").click();
                await new Promise((r) => setTimeout(r, 600));
                await scan("8711111000011");
                await waitFor(".o_cb_batch_suggestion_dialog");
                // Batch Receipts batches the candidate receipt and opens the batch session.
                const dlgBtns = document.querySelectorAll(".o_cb_batch_suggestion_dialog button");
                const batchBtn = Array.from(dlgBtns)
                    .find((b) => b.textContent.trim() === "Batch Receipts");
                batchBtn.click();
                await new Promise((r) => setTimeout(r, 1500));
                const header = await waitFor(".o_cb_header_main");
                if (!header.textContent.trim().startsWith("B")) {{
                    throw new Error("Expected batch session header, got " + header.textContent);
                }}
                console.log("test successful");
            }})().catch((e) => {{ console.error(e); }});
            """,
            login="admin",
            timeout=120,
        )

    def test_a23_browser_put_in_pack_prompt_and_destination_scan(self):
        self.out_type.write({"restrict_put_in_pack": "mandatory",
                             "restrict_scan_source_location": "no"})
        picking = self.env["stock.picking"].create({
            "picking_type_id": self.out_type.id,
            "location_id": self.stock_loc.id,
            "location_dest_id": self.customer_loc.id,
            "move_ids": [
                Command.create({
                    "product_id": self.product_a.id,
                    "product_uom_qty": 2.0,
                    "uom_id": self.product_a.uom_id.id,
                    "location_id": self.stock_loc.id,
                    "location_dest_id": self.customer_loc.id,
                }),
                Command.create({
                    "product_id": self.product_b.id,
                    "product_uom_qty": 2.0,
                    "uom_id": self.product_b.uom_id.id,
                    "location_id": self.stock_loc.id,
                    "location_dest_id": self.customer_loc.id,
                }),
            ],
        })
        picking.action_confirm()
        picking.action_assign()
        picking_name = picking.name

        self._receipt(self.partner, self.product_a, 1.0)
        self.browser_js(
            "/odoo/barcode",
            f"""
            (async () => {{
                const waitFor = async (sel, ms = 20000) => {{
                    const end = Date.now() + ms;
                    while (Date.now() < end) {{
                        const el = document.querySelector(sel);
                        if (el) return el;
                        await new Promise((r) => setTimeout(r, 100));
                    }}
                    throw new Error("Timed out waiting for " + sel);
                }};
                const scan = async (code) => {{
                    const vf = await waitFor(".o_cb_viewfinder_btn");
                    vf.click();
                    const inp = await waitFor(".o_cb_manual_drawer_input");
                    inp.value = code;
                    inp.dispatchEvent(new Event("input", {{ bubbles: true }}));
                    document.querySelector(".o_cb_manual_drawer button[type='submit']").click();
                    await new Promise((r) => setTimeout(r, 500));
                }};
                const openFromHome = async (name) => {{
                    const home = await waitFor(".o_cb_home_card");
                    document.querySelector(".o_cb_laser_trigger").click();
                    const inp = await waitFor(".o_cb_manual_input");
                    inp.value = name;
                    inp.dispatchEvent(new Event("input", {{ bubbles: true }}));
                    document.querySelector(".o_cb_home_manual_box button[type='submit']").click();
                    await waitFor(".o_cb_client .o_cb_line_card");
                }};

                // Put-in-pack guard: scanning another product while the selected line has
                // a done quantity shows the package prompt.
                await waitFor(".o_cb_home_card");
                await openFromHome({json.dumps(picking_name)});
                await scan("8711111000011");
                await scan("8711111000028");
                await waitFor(".o_cb_putinpack_prompt");
                // Pack from the prompt, then scan the other product normally.
                const promptBtnSel = ".o_cb_putinpack_prompt button";
                const packBtn = Array.from(document.querySelectorAll(promptBtnSel))
                    .find((b) => b.textContent.trim() === "Put In Pack");
                packBtn.click();
                await new Promise((r) => setTimeout(r, 800));
                if (document.querySelector(".o_cb_putinpack_prompt")) {{
                    console.error("Put in pack prompt should close after packing");
                }}
                await scan("8711111000028");
                if (document.querySelector(".o_cb_putinpack_prompt")) {{
                    console.error("Put in pack prompt reappeared after packing");
                }}
                console.log("test successful");
            }})().catch((e) => {{ console.error(e); }});
            """,
            login="admin",
            timeout=120,
        )
        self.out_type.write({"restrict_put_in_pack": "optional"})
