# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStockBarcodeQualityBridges(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.company.id)], limit=1
        )
        cls.team = cls.env["quality.alert.team"].search([], limit=1) or cls.env[
            "quality.alert.team"
        ].create({"name": "Barcode QA Team"})
        cls.passfail = cls.env.ref("quality.test_type_passfail")
        cls.product = cls.env["product.product"].create(
            {"is_storable": True, "name": "Inspected Valve", "type": "consu"}
        )
        cls.tracked_prod = cls.env["product.product"].create(
            {"is_storable": True, "name": "Tracked Sensor", "tracking": "lot", "type": "consu"}
        )
        cls.env["quality.point"].create(
            {
                "company_id": cls.company.id,
                "picking_type_ids": [Command.set([cls.warehouse.in_type_id.id])],
                "product_ids": [Command.set([cls.product.id, cls.tracked_prod.id])],
                "team_id": cls.team.id,
                "test_type_id": cls.passfail.id,
                "title": "Inbound Barcode Pass/Fail",
            }
        )
        cls.env["quality.point"].create(
            {
                "company_id": cls.company.id,
                "picking_type_ids": [Command.set([cls.warehouse.manu_type_id.id])],
                "product_ids": [Command.set([cls.product.id])],
                "team_id": cls.team.id,
                "test_type_id": cls.passfail.id,
                "title": "MO Barcode Pass/Fail",
            }
        )

    def test_a9_picking_and_batch_quality_acls_and_bypass(self):
        group_user = self.env.ref("base.group_user")
        group_stock = self.env.ref("stock.group_stock_user")
        group_barcode = self.env.ref("stock_barcode.group_barcode_user")
        group_q_mgr = self.env.ref("quality.group_quality_manager")

        operator = self.env["res.users"].create(
            {
                "group_ids": [Command.set([group_user.id, group_stock.id, group_barcode.id])],
                "login": "barcode_qa_op",
                "name": "Barcode QA Operator",
            }
        )
        manager = self.env["res.users"].create(
            {
                "group_ids": [
                    Command.set([group_user.id, group_stock.id, group_barcode.id, group_q_mgr.id])
                ],
                "login": "barcode_qa_mgr",
                "name": "Barcode QA Manager",
            }
        )
        for model_name in (
            "quality.alert.team",
            "quality.reason",
            "quality.tag",
            "quality.alert.stage",
            "quality.point",
            "quality.point.test_type",
        ):
            self.env[model_name].with_user(operator).search([], limit=1)

        receipt = self.env["stock.picking"].create(
            {
                "location_dest_id": self.warehouse.lot_stock_id.id,
                "location_id": self.warehouse.in_type_id.default_location_src_id.id,
                "move_ids": [
                    Command.create(
                        {
                            "location_dest_id": self.warehouse.lot_stock_id.id,
                            "location_id": self.warehouse.in_type_id.default_location_src_id.id,
                            "product_id": self.product.id,
                            "product_uom_qty": 1.0,
                            "uom_id": self.product.uom_id.id,
                        }
                    )
                ],
                "picking_type_id": self.warehouse.in_type_id.id,
            }
        )
        receipt.action_confirm()
        receipt.move_line_ids.write({"picked": True, "quantity": 1.0})
        payload = receipt.with_user(operator)._get_stock_barcode_data()
        self.assertTrue(payload["data"]["picking"]["quality_check_todo"])
        self.assertEqual(payload["data"]["lines"][0]["check_state"], "no_checks")

        wiz_act = receipt.with_user(operator).with_context(barcode_view=True).check_quality()
        self.assertIsInstance(wiz_act, dict)

        val_res = receipt.with_user(operator).cb_validate_transfer()
        self.assertEqual(val_res["status"], "action")

        batch = self.env["stock.picking.batch"].create(
            {
                "picking_ids": [Command.set([receipt.id])],
                "picking_type_id": self.warehouse.in_type_id.id,
            }
        )
        self.assertTrue(batch._get_stock_barcode_data()["data"]["picking"]["quality_check_todo"])
        batch_wiz = batch.with_context(barcode_view=True).action_open_quality_check_wizard()
        self.assertIsInstance(batch_wiz, dict)

        # Missing lot guard on tracked receipt
        tracked_pick = self.env["stock.picking"].create(
            {
                "location_dest_id": self.warehouse.lot_stock_id.id,
                "location_id": self.warehouse.in_type_id.default_location_src_id.id,
                "move_ids": [
                    Command.create(
                        {
                            "location_dest_id": self.warehouse.lot_stock_id.id,
                            "location_id": self.warehouse.in_type_id.default_location_src_id.id,
                            "product_id": self.tracked_prod.id,
                            "product_uom_qty": 1.0,
                            "uom_id": self.tracked_prod.uom_id.id,
                        }
                    )
                ],
                "picking_type_id": self.warehouse.in_type_id.id,
            }
        )
        tracked_pick.action_confirm()
        tracked_pick.move_line_ids.write(
            {"lot_id": False, "lot_name": False, "picked": True, "quantity": 1.0}
        )
        with self.assertRaises(UserError):
            tracked_pick.with_context(barcode_view=True).check_quality()

        # Quality Manager bypasses validation with pending check
        mgr_res = receipt.with_user(manager).cb_validate_transfer()
        self.assertEqual(mgr_res["status"], "done")

        # All checks done returns True in barcode_view context
        receipt.quality_check_ids.do_pass()
        self.assertTrue(receipt.with_context(barcode_view=True).check_quality())

    def test_a10_mo_quality_check_isolation_completion_and_cancel(self):
        mo = self.env["mrp.production"].create(
            {
                "company_id": self.company.id,
                "picking_type_id": self.warehouse.manu_type_id.id,
                "product_id": self.product.id,
                "product_qty": 1.0,
            }
        )
        mo.action_confirm()
        self.assertTrue(mo._get_stock_barcode_data()["data"]["picking"]["quality_check_todo"])
        self.assertIsInstance(mo.with_context(barcode_view=True).check_quality(), dict)

        # Pass MO-level checks; ensure any WO-bound check doesn't flip the MO flag
        mo.check_ids.do_pass()
        if "workorder_id" in self.env["quality.check"]._fields:
            wc = self.env["mrp.workcenter"].create({"name": "Barcode Test WC"})
            wo = self.env["mrp.workorder"].create(
                {
                    "name": "Step Op",
                    "uom_id": self.product.uom_id.id,
                    "production_id": mo.id,
                    "workcenter_id": wc.id,
                }
            )
            self.env["quality.check"].create(
                {
                    "company_id": self.company.id,
                    "product_id": self.product.id,
                    "production_id": mo.id,
                    "team_id": self.team.id,
                    "test_type_id": self.passfail.id,
                    "title": "WO Only Step",
                    "workorder_id": wo.id,
                }
            )
            mo.invalidate_recordset(["quality_check_todo"])
        self.assertFalse(mo._get_stock_barcode_data()["data"]["picking"]["quality_check_todo"])
        self.assertTrue(mo.with_context(barcode_view=True).check_quality())

        # Cancel MO clears undone MO-level checks
        mo_cancel = self.env["mrp.production"].create(
            {
                "company_id": self.company.id,
                "picking_type_id": self.warehouse.manu_type_id.id,
                "product_id": self.product.id,
                "product_qty": 1.0,
            }
        )
        mo_cancel.action_confirm()
        self.assertTrue(mo_cancel.check_ids.filtered(lambda c: c.quality_state == "none"))
        mo_cancel.action_cancel()
        self.assertFalse(mo_cancel.check_ids.filtered(lambda c: c.quality_state == "none"))
