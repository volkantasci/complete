# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase, new_test_user


@tagged("post_install", "-at_install")
class TestStockBarcodeQualityControl(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.company.id)], limit=1
        )
        cls.team = cls.env["quality.alert.team"].search([], limit=1) or cls.env[
            "quality.alert.team"
        ].create({"name": "Barcode QC Team"})
        cls.passfail = cls.env.ref("quality.test_type_passfail")
        cls.plain_product = cls.env["product.product"].create(
            {"name": "Barcode Valve", "is_storable": True, "type": "consu"}
        )
        cls.tracked_product = cls.env["product.product"].create(
            {"name": "Barcode Sensor", "is_storable": True, "type": "consu", "tracking": "lot"}
        )
        cls.env["quality.point"].create(
            {
                "company_id": cls.company.id,
                "picking_type_ids": [Command.set([cls.warehouse.in_type_id.id])],
                "product_ids": [Command.set([cls.plain_product.id, cls.tracked_product.id])],
                "team_id": cls.team.id,
                "test_type_id": cls.passfail.id,
                "title": "Inbound Barcode Check",
            }
        )
        cls.barcode_operator = new_test_user(
            cls.env,
            login="sbqc_barcode_user",
            groups="base.group_user,stock.group_stock_user,stock_barcode.group_barcode_user",
        )

    def _receipt(self, product, qty=1.0):
        picking = self.env["stock.picking"].create(
            {
                "picking_type_id": self.warehouse.in_type_id.id,
                "location_id": self.warehouse.in_type_id.default_location_src_id.id,
                "location_dest_id": self.warehouse.lot_stock_id.id,
                "move_ids": [
                    Command.create(
                        {
                            "product_id": product.id,
                            "product_uom_qty": qty,
                            "uom_id": product.uom_id.id,
                            "location_id": self.warehouse.in_type_id.default_location_src_id.id,
                            "location_dest_id": self.warehouse.lot_stock_id.id,
                        }
                    )
                ],
            }
        )
        picking.action_confirm()
        picking.move_line_ids.write({"picked": True, "quantity": qty})
        return picking

    def test_barcode_user_quality_acl_access(self):
        reader_models = (
            "quality.alert.team",
            "quality.reason",
            "quality.tag",
            "quality.alert.stage",
            "quality.point",
            "quality.point.test_type",
        )
        for model_name in reader_models:
            model = self.env[model_name]
            self.assertTrue(
                model.with_user(self.barcode_operator).has_access("read"), model_name
            )
        for model_name in ("quality.check", "quality.alert"):
            self.assertTrue(
                self.env[model_name].with_user(self.barcode_operator).has_access("read")
            )
            self.assertTrue(
                self.env[model_name].with_user(self.barcode_operator).has_access("create")
            )
            self.assertTrue(
                self.env[model_name].with_user(self.barcode_operator).has_access("write")
            )
        for model_name in ("quality.check.wizard", "quality.check.on.demand"):
            model = self.env[model_name]
            self.assertTrue(model.with_user(self.barcode_operator).has_access("create"))
            self.assertTrue(model.with_user(self.barcode_operator).has_access("read"))

        # A plain stock user without the barcode group lacks the bridge ACLs.
        plain = new_test_user(
            self.env, login="sbqc_plain_stock", groups="base.group_user,stock.group_stock_user"
        )
        for model_name in ("quality.check", "quality.point.test_type", "quality.reason"):
            model = self.env[model_name]
            if not plain.has_group("quality.group_quality_user"):
                self.assertFalse(model.with_user(plain).has_access("read"), model_name)

    def test_serialized_state_single_and_batch_and_move_line_fields(self):
        self.assertIn("check_state", self.env["stock.move.line"]._get_fields_stock_barcode())
        received = self._receipt(self.plain_product)
        data = received._get_stock_barcode_data()
        self.assertTrue(data["data"]["picking"]["quality_check_todo"])
        self.assertFalse(data["data"]["picking"]["quality_check_fail"])
        # Product-level check is not bound to the move line, so the line has no checks.
        self.assertEqual(received.quality_check_ids.move_line_id, self.env["stock.move.line"])
        self.assertEqual(data["data"]["lines"][0]["check_state"], "no_checks")

        # A check bound to the move line drives the serialized check_state.
        ml = received.move_line_ids[:1]
        line_check = self.env["quality.check"].create(
            {
                "picking_id": received.id,
                "move_id": ml.move_id.id,
                "move_line_id": ml.id,
                "product_id": self.plain_product.id,
                "team_id": self.team.id,
                "test_type_id": self.passfail.id,
            }
        )
        ml.invalidate_recordset(["check_state", "quality_check_ids"])
        received.invalidate_recordset(["quality_check_todo", "quality_check_fail"])
        data = received._get_stock_barcode_data()
        self.assertEqual(data["data"]["lines"][0]["check_state"], "in_progress")
        self.assertTrue(data["data"]["picking"]["quality_check_todo"])
        line_check.do_pass()
        ml.invalidate_recordset(["check_state", "quality_check_ids"])
        received.invalidate_recordset(["quality_check_todo", "quality_check_fail"])
        data = received._get_stock_barcode_data()
        self.assertEqual(data["data"]["lines"][0]["check_state"], "pass")
        # The separately generated product-level check stays pending until it is passed.
        pending = received.quality_check_ids.filtered(lambda c: c.quality_state == "none")
        self.assertTrue(pending)
        self.assertTrue(data["data"]["picking"]["quality_check_todo"])
        pending.do_pass()
        received.invalidate_recordset(["quality_check_todo", "quality_check_fail"])
        self.assertFalse(
            received.quality_check_ids.filtered(lambda c: c.quality_state == "none")
        )
        self.assertFalse(received._get_stock_barcode_data()["data"]["picking"]["quality_check_todo"])

        # A failed line check sets quality_check_fail on the picking header and line.
        received2 = self._receipt(self.plain_product)
        ml2 = received2.move_line_ids[:1]
        line_check2 = self.env["quality.check"].create(
            {
                "picking_id": received2.id,
                "move_id": ml2.move_id.id,
                "move_line_id": ml2.id,
                "product_id": self.plain_product.id,
                "team_id": self.team.id,
                "test_type_id": self.passfail.id,
            }
        )
        line_check2.do_fail()
        ml2.invalidate_recordset(["check_state", "quality_check_ids"])
        received2.invalidate_recordset(["quality_check_todo", "quality_check_fail"])
        data2 = received2._get_stock_barcode_data()
        self.assertTrue(data2["data"]["picking"]["quality_check_fail"])
        self.assertEqual(data2["data"]["lines"][0]["check_state"], "fail")

        # Batch serialization exposes quality_check_todo from its pickings.
        received2.quality_check_ids.filtered(lambda c: c.quality_state == "none").do_pass()
        pending_pick = self._receipt(self.plain_product)
        done_pick = self._receipt(self.plain_product)
        done_pick.quality_check_ids.do_pass()
        batch = self.env["stock.picking.batch"].create(
            {
                "picking_type_id": self.warehouse.in_type_id.id,
                "picking_ids": [Command.set([pending_pick.id, done_pick.id])],
            }
        )
        batch.invalidate_recordset(["quality_check_todo"])
        batch_data = batch._get_stock_barcode_data()
        self.assertTrue(batch_data["data"]["picking"]["quality_check_todo"])
        self.assertEqual(len(batch_data["data"]["lines"]), 2)
        # With every picking's checks completed, the batch has nothing pending.
        pending_pick.quality_check_ids.do_pass()
        done_batch = self.env["stock.picking.batch"].create(
            {
                "picking_type_id": self.warehouse.in_type_id.id,
                "picking_ids": [Command.set([pending_pick.id, done_pick.id])],
            }
        )
        done_batch.invalidate_recordset(["quality_check_todo"])
        self.assertFalse(
            done_batch._get_stock_barcode_data()["data"]["picking"]["quality_check_todo"]
        )

    def test_tracked_line_missing_lot_guards_and_batch_guard(self):
        tracked = self._receipt(self.tracked_product)
        tracked.move_line_ids.write(
            {"lot_id": False, "lot_name": False, "picked": True, "quantity": 1.0}
        )
        with self.assertRaises(UserError):
            tracked.with_context(barcode_view=True).check_quality()
        batch = self.env["stock.picking.batch"].create(
            {
                "picking_type_id": self.warehouse.in_type_id.id,
                "picking_ids": [Command.set([tracked.id])],
            }
        )
        with self.assertRaises(UserError):
            batch.with_context(barcode_view=True).action_open_quality_check_wizard()

        # Providing a lot name satisfies the guard and opens the wizard.
        tracked.move_line_ids.write({"lot_name": "LOT-BC-001"})
        action = tracked.with_context(barcode_view=True).check_quality()
        self.assertIsInstance(action, dict)
        self.assertEqual(action["res_model"], "quality.check.wizard")
        batch_action = batch.with_context(barcode_view=True).action_open_quality_check_wizard()
        self.assertIsInstance(batch_action, dict)
        self.assertEqual(batch_action["res_model"], "quality.check.wizard")

    def test_non_manager_validation_and_quality_manager_bypass(self):
        receipt = self._receipt(self.plain_product)
        self.assertTrue(receipt.quality_check_todo)
        # Non-manager barcode user cannot validate while checks are pending.
        with self.assertRaises(UserError):
            receipt.with_user(self.barcode_operator).button_validate()
        res = receipt.with_user(self.barcode_operator).cb_validate_transfer()
        self.assertEqual(res["status"], "action")
        # Quality Manager bypasses the pending-check gate.
        manager = new_test_user(
            self.env,
            login="sbqc_quality_mgr",
            groups=(
                "base.group_user,stock.group_stock_user,"
                "stock_barcode.group_barcode_user,quality.group_quality_manager"
            ),
        )
        mgr_res = receipt.with_user(manager).cb_validate_transfer()
        self.assertEqual(mgr_res["status"], "done")
        # Completed checks let a barcode user validate normally.
        receipt2 = self._receipt(self.plain_product)
        receipt2.quality_check_ids.do_pass()
        receipt2.invalidate_recordset(["quality_check_todo"])
        res2 = receipt2.with_user(self.barcode_operator).cb_validate_transfer()
        self.assertEqual(res2["status"], "done")
        # On-demand check wizard is exposed on single transfers and not on batches.
        on_demand = self.env["stock.picking"].create(
            {
                "picking_type_id": self.warehouse.out_type_id.id,
                "location_id": self.warehouse.lot_stock_id.id,
                "location_dest_id": self.warehouse.out_type_id.default_location_dest_id.id,
            }
        )
        demand_act = on_demand.action_open_on_demand_quality_check()
        self.assertEqual(demand_act["res_model"], "quality.check.on.demand")
        self.assertEqual(demand_act["target"], "new")
        batch = self.env["stock.picking.batch"].create(
            {
                "picking_type_id": self.warehouse.out_type_id.id,
                "picking_ids": [Command.set([on_demand.id])],
            }
        )
        self.assertFalse(hasattr(batch, "action_open_on_demand_quality_check"))
        # Wizard create action requires quality user (or barcode bridge ACL).
        self.assertTrue(
            self.env["quality.check.on.demand"].with_user(self.barcode_operator).has_access("create")
        )
