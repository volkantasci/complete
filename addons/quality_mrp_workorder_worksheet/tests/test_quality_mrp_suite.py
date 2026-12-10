# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestQualityMrpWorkorderSuite(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.mrp_type = cls.env["stock.picking.type"].search(
            [("code", "=", "mrp_operation"), ("company_id", "=", cls.company.id)], limit=1
        )
        cls.team = cls.env["quality.alert.team"].create({"name": "Factory QA Team"})
        cls.tt_pf = cls.env.ref("quality.test_type_passfail")
        cls.tt_measure = cls.env.ref("quality.test_type_measure")
        cls.tt_ws = cls.env.ref("quality_control_worksheet.test_type_worksheet")
        cls.tt_inst = cls.env.ref("quality.test_type_instructions")
        cls.wc = cls.env["mrp.workcenter"].create({"name": "Final Assembly WC"})
        cls.product = cls.env["product.product"].create(
            {"name": "Precision Pump", "is_storable": True}
        )
        cls.other_product = cls.env["product.product"].create(
            {"name": "Unrelated Valve", "is_storable": True}
        )
        cls.serial_product = cls.env["product.product"].create(
            {"name": "Serialized Rotor", "is_storable": True, "tracking": "serial"}
        )
        cls.fail_loc = cls.env["stock.location"].create(
            {
                "name": "QA Quarantine Bin",
                "usage": "internal",
                "location_id": cls.mrp_type.warehouse_id.view_location_id.id,
            }
        )
        cls.mrp_user = new_test_user(
            cls.env,
            login="e3_mrp_operator",
            groups="base.group_user,mrp.group_mrp_user",
        )
        cls.qa_manager = new_test_user(
            cls.env,
            login="e3_qa_manager",
            groups="base.group_user,mrp.group_mrp_user,quality.group_quality_manager",
        )

    def test_a5_mo_quality_checks_constraints_failure_routing_and_gate(self):
        # Reject move_line on mrp_operation picking type
        with self.assertRaises(ValidationError):
            self.env["quality.point"].create(
                {
                    "title": "Invalid Qty Check",
                    "picking_type_ids": [Command.set([self.mrp_type.id])],
                    "product_ids": [Command.set([self.product.id])],
                    "measure_on": "move_line",
                    "team_id": self.team.id,
                    "test_type_id": self.tt_pf.id,
                }
            )

        qcp = self.env["quality.point"].create(
            {
                "title": "Output Visual Check",
                "picking_type_ids": [Command.set([self.mrp_type.id])],
                "product_ids": [Command.set([self.product.id])],
                "measure_on": "product",
                "team_id": self.team.id,
                "test_type_id": self.tt_pf.id,
            }
        )
        mo = self.env["mrp.production"].create(
            {
                "product_id": self.product.id,
                "product_qty": 3.0,
                "picking_type_id": self.mrp_type.id,
            }
        )
        mo.action_confirm()
        self.assertEqual(len(mo.check_ids), 1)
        chk = mo.check_ids
        self.assertEqual(chk.point_id, qcp)
        self.assertTrue(mo.quality_check_todo)

        # Reject unrelated product on MO check
        with self.assertRaises(ValidationError):
            self.env["quality.check"].create(
                {
                    "production_id": mo.id,
                    "product_id": self.other_product.id,
                    "team_id": self.team.id,
                    "test_type_id": self.tt_pf.id,
                    "measure_on": "product",
                }
            )

        # Standard MRP user is blocked; wizard context returns warning notification
        with self.assertRaises(UserError):
            mo.with_user(self.mrp_user)._check_qc_status()
        notif = mo.with_user(self.mrp_user).with_context(from_wizard=True)._check_qc_status()
        self.assertEqual(notif.get("tag"), "display_notification")

        # Quality manager bypasses pending gate
        self.assertTrue(mo.with_user(self.qa_manager)._check_qc_status())

        # Failure location redirect moves finished stock destination
        chk._move_to_failure_location(self.fail_loc.id)
        self.assertEqual(mo.move_finished_ids[:1].location_dest_id, self.fail_loc)

        # Serial unpick on do_fail
        sn_mo = self.env["mrp.production"].create(
            {
                "product_id": self.serial_product.id,
                "product_qty": 1.0,
                "picking_type_id": self.mrp_type.id,
            }
        )
        sn_mo.action_confirm()
        sn_move = sn_mo.move_finished_ids[:1]
        sn_move.picked = True
        sn_chk = self.env["quality.check"].create(
            {
                "production_id": sn_mo.id,
                "move_id": sn_move.id,
                "product_id": self.serial_product.id,
                "team_id": self.team.id,
                "test_type_id": self.tt_pf.id,
                "measure_on": "product",
            }
        )
        sn_chk.do_fail()
        self.assertFalse(sn_move.picked)

        # Cancel deletes open order-level checks
        mo.action_cancel()
        self.assertFalse(chk.exists())

    def test_a6_group_implication_and_workorder_step_isolation(self):
        self.assertTrue(self.mrp_user.has_group("quality.group_quality_user"))

        bom = self.env["mrp.bom"].create(
            {"product_tmpl_id": self.product.product_tmpl_id.id, "product_qty": 1.0}
        )
        op = self.env["mrp.routing.workcenter"].create(
            {"name": "Torque Bolts", "bom_id": bom.id, "workcenter_id": self.wc.id}
        )
        with self.assertRaises(ValidationError):
            self.env["quality.point"].create(
                {
                    "title": "Bad On Demand Step",
                    "operation_id": op.id,
                    "measure_frequency_type": "on_demand",
                    "team_id": self.team.id,
                    "test_type_id": self.tt_pf.id,
                }
            )
        op_pt = self.env["quality.point"].create(
            {
                "title": "Verify Torque",
                "operation_id": op.id,
                "product_ids": [Command.set([self.product.id])],
                "team_id": self.team.id,
                "test_type_id": self.tt_pf.id,
            }
        )
        mo = self.env["mrp.production"].create(
            {
                "product_id": self.product.id,
                "product_qty": 1.0,
                "bom_id": bom.id,
                "picking_type_id": self.mrp_type.id,
            }
        )
        mo.action_confirm()
        self.assertFalse(mo.check_ids, "Work-order steps must not leak into MO check_ids")
        self.assertEqual(len(mo.workorder_ids.check_ids), 1)
        self.team.invalidate_recordset(["check_count"])
        self.assertEqual(self.team.check_count, 0)

        # Archived BoM routing points excluded from product control point count
        self.product.product_tmpl_id.invalidate_recordset(["quality_control_point_qty"])
        before = self.product.product_tmpl_id.quality_control_point_qty
        bom.active = False
        op_pt.invalidate_recordset(["bom_active"])
        self.product.product_tmpl_id.invalidate_recordset(["quality_control_point_qty"])
        self.assertLess(self.product.product_tmpl_id.quality_control_point_qty, before)

        pt_act = self.product.action_see_quality_control_points()
        self.assertEqual(pt_act["context"].get("search_default_quality_points"), 1)
        chk_act = self.product.action_see_quality_checks()
        self.assertEqual(chk_act["context"].get("search_default_quality_checks"), 1)

    def test_a7_a8_shop_floor_steps_measure_failure_report_and_worksheet(self):
        ws_tpl = self.env["worksheet.template"].create(
            {
                "name": "Pump Final Sheet",
                "res_model": "quality.check",
            }
        )
        bom = self.env["mrp.bom"].create(
            {"product_tmpl_id": self.product.product_tmpl_id.id, "product_qty": 1.0}
        )
        op = self.env["mrp.routing.workcenter"].create(
            {"name": "Inspect Unit", "bom_id": bom.id, "workcenter_id": self.wc.id}
        )
        self.env["quality.point"].create(
            {
                "title": "Surface Check",
                "sequence": 10,
                "operation_id": op.id,
                "team_id": self.team.id,
                "test_type_id": self.tt_pf.id,
            }
        )
        self.env["quality.point"].create(
            {
                "title": "Bore Diameter",
                "sequence": 20,
                "operation_id": op.id,
                "team_id": self.team.id,
                "test_type_id": self.tt_measure.id,
                "norm": 50.0,
                "norm_unit": "mm",
                "tolerance_min": 49.5,
                "tolerance_max": 50.5,
                "failure_message": "<p>Send shaft to rework bench.</p>",
            }
        )
        self.env["quality.point"].create(
            {
                "title": "Signoff Worksheet",
                "sequence": 30,
                "operation_id": op.id,
                "team_id": self.team.id,
                "test_type_id": self.tt_ws.id,
                "worksheet_template_id": ws_tpl.id,
            }
        )
        mo = self.env["mrp.production"].create(
            {
                "product_id": self.product.id,
                "product_qty": 1.0,
                "bom_id": bom.id,
                "picking_type_id": self.mrp_type.id,
            }
        )
        mo.action_confirm()
        wo = mo.workorder_ids[:1]
        steps = wo.check_ids.ordered_checks()
        s_pf, s_meas, s_ws = steps[0], steps[1], steps[2]

        s_pf.action_pass_and_next()
        self.assertEqual(s_pf.quality_state, "pass")
        self.assertEqual(s_pf.result, "passed")
        self.assertEqual(wo.current_quality_check_id, s_meas)

        s_meas.measure = 52.0
        fail_act = s_meas.do_measure()
        self.assertEqual(s_meas.quality_state, "fail")
        self.assertEqual(s_meas.result, "52 mm")
        self.assertIsInstance(fail_act, dict)
        self.assertEqual(fail_act.get("res_model"), "quality.check.wizard")
        self.assertEqual(wo.current_quality_check_id, s_ws)

        # Worksheet step auto-creates backing wizard and completes cleanly
        fill_act = s_ws.action_fill_sheet()
        self.assertEqual(fill_act.get("res_model"), "quality.check")
        ws_res = s_ws.action_worksheet_check()
        self.assertEqual(s_ws.quality_state, "pass")
        self.assertEqual(ws_res.get("type"), "ir.actions.act_window_close")

        # Report template shows Work Order origin and filters foreign product lots
        good_lot = self.env["stock.lot"].create(
            {"name": "PUMP-LOT-01", "product_id": self.product.id}
        )
        bad_lot = self.env["stock.lot"].create(
            {"name": "VALVE-LOT-99", "product_id": self.other_product.id}
        )
        s_pf.lot_ids = [Command.set([good_lot.id, bad_lot.id])]
        html_out = self.env["ir.qweb"]._render(
            "quality_control.report_quality_check_document", {"doc": s_pf}
        )
        text = str(html_out)
        self.assertIn("PUMP-LOT-01", text)
        self.assertNotIn("VALVE-LOT-99", text)
        self.assertIn(wo.display_name, text)

    def test_a14_multicompany_check_isolation(self):
        company_b = self.env["res.company"].create({"name": "Subsidiary Plant B"})
        mo_a = self.env["mrp.production"].create(
            {"product_id": self.product.id, "product_qty": 1.0, "company_id": self.company.id}
        )
        team_b = self.env["quality.alert.team"].create(
            {"name": "Plant B Team", "company_id": company_b.id}
        )
        with self.assertRaises(UserError):
            self.env["quality.check"].create(
                {
                    "production_id": mo_a.id,
                    "product_id": self.product.id,
                    "team_id": team_b.id,
                    "company_id": company_b.id,
                    "test_type_id": self.tt_inst.id,
                }
            )
