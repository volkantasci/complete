# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, timedelta

from odoo import Command
from odoo.addons.stock_fleet_enterprise import uninstall_hook as fleet_uninstall_hook
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests.common import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestOpsQualityAndFleetBridges(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.team = cls.env["quality.alert.team"].create({"name": "Inbound Ops QA"})
        cls.tt_pf = cls.env.ref("quality.test_type_passfail")
        cls.vendor = cls.env["res.partner"].create({"name": "Precision Foundry Ltd"})
        cls.product_a = cls.env["product.product"].create(
            {"name": "Cast Housing A", "is_storable": True}
        )
        cls.product_b = cls.env["product.product"].create(
            {"name": "Cast Housing B", "is_storable": True}
        )
        cls.repair_type = cls.env["stock.picking.type"].search(
            [("code", "=", "repair_operation"), ("company_id", "=", cls.company.id)], limit=1
        )
        cls.in_type = cls.env["stock.picking.type"].search(
            [("code", "=", "incoming"), ("company_id", "=", cls.company.id)], limit=1
        )
        cls.fail_loc = cls.env["stock.location"].create(
            {
                "name": "Repair Quarantine",
                "usage": "internal",
                "location_id": cls.in_type.warehouse_id.view_location_id.id,
            }
        )
        cls.stock_user = new_test_user(
            cls.env,
            login="e3_repair_tech",
            groups="base.group_user,stock.group_stock_user",
        )

    def test_a10_subcontracting_move_line_unlink_clears_checks_without_access_error(self):
        picking = self.env["stock.picking"].create(
            {
                "partner_id": self.vendor.id,
                "picking_type_id": self.in_type.id,
                "location_id": self.in_type.default_location_src_id.id,
                "location_dest_id": self.in_type.default_location_dest_id.id,
            }
        )
        move = self.env["stock.move"].create(
            {
                "product_id": self.product_a.id,
                "product_uom_qty": 1.0,
                "picking_id": picking.id,
                "location_id": picking.location_id.id,
                "location_dest_id": picking.location_dest_id.id,
            }
        )
        ml = self.env["stock.move.line"].create(
            {
                "move_id": move.id,
                "picking_id": picking.id,
                "product_id": self.product_a.id,
                "location_id": picking.location_id.id,
                "location_dest_id": picking.location_dest_id.id,
                "quantity": 1.0,
            }
        )
        chk = self.env["quality.check"].create(
            {
                "picking_id": picking.id,
                "move_id": move.id,
                "move_line_id": ml.id,
                "product_id": self.product_a.id,
                "team_id": self.team.id,
                "test_type_id": self.tt_pf.id,
            }
        )
        portal_user = new_test_user(self.env, login="e3_sub_portal", groups="base.group_portal")
        # Non-subcontractor portal user remains blocked
        with self.assertRaises(AccessError):
            ml.with_user(portal_user)._unlink_quality_check()
        # Subcontractor portal user unlinks pending check via bridge sudo path
        self.env["mrp.bom"].create(
            {
                "product_tmpl_id": self.product_a.product_tmpl_id.id,
                "product_qty": 1.0,
                "type": "subcontract",
                "subcontractor_ids": [Command.set([portal_user.commercial_partner_id.id])],
            }
        )
        portal_user.commercial_partner_id.invalidate_recordset(["is_subcontractor"])
        ml.with_user(portal_user)._unlink_quality_check()
        self.assertFalse(chk.exists())

    def test_a11_purchase_order_vendor_quality_rate(self):
        po = self.env["purchase.order"].create(
            {
                "partner_id": self.vendor.id,
                "order_line": [
                    Command.create(
                        {
                            "product_id": self.product_a.id,
                            "product_qty": 5.0,
                            "price_unit": 25.0,
                        }
                    )
                ],
            }
        )
        self.assertEqual(po.quality_check_count, 0)
        for state in ("pass", "pass", "pass", "pass", "fail"):
            self.env["quality.check"].create(
                {
                    "partner_id": self.vendor.id,
                    "product_id": self.product_a.id,
                    "team_id": self.team.id,
                    "test_type_id": self.tt_pf.id,
                    "quality_state": state,
                }
            )
        self.vendor.invalidate_recordset(["quality_check_count", "quality_rate"])
        po.invalidate_recordset(["quality_check_count", "quality_rate"])
        self.assertEqual(po.quality_check_count, 5)
        self.assertAlmostEqual(po.quality_rate, 80.0, places=1)
        act = po.action_see_quality_rate()
        self.assertEqual(act["res_model"], "quality.check")

    def test_a12_repair_quality_checks_sync_and_gate(self):
        with self.assertRaises(ValidationError):
            self.env["quality.point"].create(
                {
                    "title": "Bad Repair Qty Point",
                    "picking_type_ids": [Command.set([self.repair_type.id])],
                    "product_ids": [Command.set([self.product_a.id])],
                    "measure_on": "move_line",
                    "team_id": self.team.id,
                    "test_type_id": self.tt_pf.id,
                }
            )

        self.env["quality.point"].create(
            {
                "title": "Repair Final Inspection",
                "picking_type_ids": [Command.set([self.repair_type.id])],
                "measure_on": "product",
                "team_id": self.team.id,
                "test_type_id": self.tt_pf.id,
            }
        )
        repair = self.env["repair.order"].create(
            {
                "product_id": self.product_a.id,
                "product_qty": 1.0,
                "picking_type_id": self.repair_type.id,
            }
        )
        repair.action_validate()
        self.assertEqual(len(repair.quality_check_ids), 1)
        self.assertTrue(repair.quality_check_todo)

        # Product update replaces open product check
        repair.product_id = self.product_b
        self.assertEqual(repair.quality_check_ids.mapped("product_id"), self.product_b)

        # Standard user cannot complete repair while check is open
        with self.assertRaises(UserError):
            repair.with_user(self.stock_user).action_repair_done()

        # Failure location moves destination
        repair.quality_check_ids._move_to_failure_location(self.fail_loc.id)
        self.assertEqual(repair.product_location_dest_id, self.fail_loc)

        # Cancel drops pending check
        open_chk = repair.quality_check_ids
        repair.action_repair_cancel()
        self.assertFalse(open_chk.exists())

    def test_a13_dispatch_gantt_empty_rows_map_action_and_uninstall(self):
        out_type = self.env["stock.picking.type"].search(
            [("code", "=", "outgoing"), ("company_id", "=", self.company.id)], limit=1
        )
        dock = self.env["stock.location"].create(
            {
                "name": "Loading Dock 7",
                "usage": "internal",
                "location_id": out_type.warehouse_id.view_location_id.id,
            }
        )
        pick = self.env["stock.picking"].create(
            {
                "partner_id": self.vendor.id,
                "picking_type_id": out_type.id,
                "location_id": out_type.default_location_src_id.id,
                "location_dest_id": out_type.default_location_dest_id.id,
            }
        )
        now = datetime.utcnow().replace(hour=8, minute=0, second=0, microsecond=0)
        batch = self.env["stock.picking.batch"].create(
            {
                "picking_type_id": out_type.id,
                "picking_ids": [Command.set([pick.id])],
                "scheduled_date": now,
                "end_date": now + timedelta(hours=2),
                "dock_id": dock.id,
            }
        )
        map_act = batch.action_picking_map_view()
        self.assertEqual(map_act["res_model"], "stock.picking")
        self.assertIn(pick.id, map_act["domain"][0][2])

        gantt_data = self.env["stock.picking.batch"].get_gantt_data(
            domain=[("id", "=", -1)],
            groupby=["dock_id"],
            read_specification={"name": {}},
            start_date=now - timedelta(days=1),
            stop_date=now + timedelta(days=7),
        )
        group_ids = [
            g["dock_id"][0]
            for g in gantt_data.get("groups", [])
            if isinstance(g.get("dock_id"), (list, tuple)) and g["dock_id"]
        ]
        self.assertIn(dock.id, group_ids, "Empty dock row must be retained in Dispatch Gantt")

        fleet_uninstall_hook(self.env)
        act = self.env.ref("stock.stock_picking_batch_action")
        self.assertEqual(act.view_mode, "list,kanban,form")
