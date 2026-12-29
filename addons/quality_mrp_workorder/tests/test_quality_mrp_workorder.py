# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase, new_test_user
from odoo.tools.safe_eval import safe_eval


@tagged("post_install", "-at_install")
class TestQualityMrpWorkorder(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.mrp_type = cls.env["stock.picking.type"].search(
            [("code", "=", "mrp_operation"), ("company_id", "=", cls.company.id)], limit=1
        )
        cls.team = cls.env["quality.alert.team"].create({"name": "Workorder QA Team"})
        cls.tt_pf = cls.env.ref("quality.test_type_passfail")
        cls.tt_measure = cls.env.ref("quality.test_type_measure")
        cls.tt_inst = cls.env.ref("quality.test_type_instructions")
        cls.wc = cls.env["mrp.workcenter"].create({"name": "Assembly WC"})
        cls.product = cls.env["product.product"].create(
            {"name": "Gearbox Assembly", "is_storable": True}
        )
        cls.other_product = cls.env["product.product"].create(
            {"name": "Other Valve", "is_storable": True}
        )

    def _bom_with_operation(self):
        bom = self.env["mrp.bom"].create(
            {"product_tmpl_id": self.product.product_tmpl_id.id, "product_qty": 1.0}
        )
        op = self.env["mrp.routing.workcenter"].create(
            {
                "name": "Torque Step",
                "bom_id": bom.id,
                "workcenter_id": self.wc.id,
                "time_cycle_manual": 30.0,
            }
        )
        return bom, op

    def _confirmed_mo(self, bom):
        mo = self.env["mrp.production"].create(
            {
                "product_id": self.product.id,
                "product_qty": 1.0,
                "bom_id": bom.id,
                "picking_type_id": self.mrp_type.id,
            }
        )
        mo.action_confirm()
        return mo

    def test_group_implication_and_operation_point_domain(self):
        mrp_user = new_test_user(
            self.env, login="qmw_mrp_user", groups="base.group_user,mrp.group_mrp_user"
        )
        self.assertTrue(mrp_user.has_group("quality.group_quality_user"))
        bom, op = self._bom_with_operation()
        point = self.env["quality.point"].create(
            {
                "title": "Check Torque",
                "operation_id": op.id,
                "product_ids": [Command.set([self.product.id])],
                "team_id": self.team.id,
                "test_type_id": self.tt_pf.id,
                "measure_frequency_type": "all",
            }
        )
        self.assertEqual(point.bom_id, bom)
        self.assertTrue(point.bom_active)
        # The archived BoM flag follows the operation's BoM active state.
        bom.active = False
        point.invalidate_recordset(["bom_active"])
        self.assertFalse(point.bom_active)
        bom.active = True
        point.invalidate_recordset(["bom_active"])
        self.assertTrue(point.bom_active)
        # Domain used for production checks excludes work-order points.
        domain = self.env["quality.point"]._get_domain_for_production(
            [("active", "=", True)]
        )
        self.assertIn(("operation_id", "=", False), domain)
        # Control-point domain for a product excludes points on an archived BoM.
        bom.active = False
        point.invalidate_recordset(["bom_active"])
        product_domain = self.product.product_tmpl_id._get_product_quality_point_domain(
            [self.product.id]
        )
        self.assertIn(("bom_active", "=", True), product_domain)
        self.assertIn("|", product_domain)
        matched = self.env["quality.point"].search(domain=product_domain)
        self.assertNotIn(point, matched)
        bom.active = True
        point.invalidate_recordset(["bom_active"])
        matched = self.env["quality.point"].search(
            domain=self.product.product_tmpl_id._get_product_quality_point_domain(
                [self.product.id]
            )
        )
        self.assertIn(point, matched)

    def test_on_demand_operation_step_is_forbidden(self):
        _bom, op = self._bom_with_operation()
        with self.assertRaises(ValidationError):
            self.env["quality.point"].create(
                {
                    "title": "Invalid On Demand Step",
                    "operation_id": op.id,
                    "team_id": self.team.id,
                    "test_type_id": self.tt_pf.id,
                    "measure_frequency_type": "on_demand",
                }
            )
        # Allowed non-operation point may still use on_demand frequency.
        point = self.env["quality.point"].create(
            {
                "title": "Manual Final Check",
                "product_ids": [Command.set([self.product.id])],
                "picking_type_ids": [Command.set([self.mrp_type.id])],
                "team_id": self.team.id,
                "test_type_id": self.tt_pf.id,
                "measure_frequency_type": "on_demand",
            }
        )
        self.assertEqual(point.measure_frequency_type, "on_demand")
        # Updating an existing operation point to on_demand is rejected too.
        good = self.env["quality.point"].create(
            {
                "title": "Valid Operation Step",
                "operation_id": op.id,
                "team_id": self.team.id,
                "test_type_id": self.tt_pf.id,
            }
        )
        with self.assertRaises(ValidationError):
            good.write({"measure_frequency_type": "on_demand"})

    def test_wo_checks_team_count_and_search_filters(self):
        bom, op = self._bom_with_operation()
        steps = self.env["quality.point"].create(
            [
                {
                    "title": "Step Pass/Fail",
                    "sequence": 10,
                    "operation_id": op.id,
                    "team_id": self.team.id,
                    "test_type_id": self.tt_pf.id,
                },
                {
                    "title": "Step Measure",
                    "sequence": 20,
                    "operation_id": op.id,
                    "team_id": self.team.id,
                    "test_type_id": self.tt_measure.id,
                    "norm": 10.0,
                    "norm_unit": "mm",
                    "tolerance_min": 9.0,
                    "tolerance_max": 11.0,
                },
            ]
        )
        mo = self._confirmed_mo(bom)
        wo = mo.workorder_ids[:1]
        self.assertEqual(len(wo.check_ids), 2)
        self.assertEqual(set(wo.check_ids.mapped("point_id").ids), set(steps.ids))
        self.assertTrue(wo.check_ids.filtered(lambda c: c.operation_id == op))
        # Work-order steps are not counted in the team's open-check count.
        self.team.invalidate_recordset(["check_count"])
        self.assertEqual(self.team.check_count, 0)

        # A regular MO-level check is counted by the team.
        mo_point = self.env["quality.point"].create(
            {
                "title": "MO Final Check",
                "product_ids": [Command.set([self.product.id])],
                "picking_type_ids": [Command.set([self.mrp_type.id])],
                "team_id": self.team.id,
                "test_type_id": self.tt_pf.id,
                "measure_frequency_type": "all",
            }
        )
        simple_bom = self.env["mrp.bom"].create(
            {"product_tmpl_id": self.product.product_tmpl_id.id, "product_qty": 1.0}
        )
        mo2 = self._confirmed_mo(simple_bom)
        self.assertEqual(set(mo2.check_ids.mapped("point_id").ids), {mo_point.id})
        self.team.invalidate_recordset(["check_count"])
        self.assertEqual(self.team.check_count, 1)

        # The team's open-check list uses the Quality Checks filter.
        action = self.team.action_open_quality_check_team()
        self.assertEqual(action["context"].get("search_default_quality_checks"), 1)
        self.assertEqual(action["context"].get("search_default_team_id"), self.team.id)

        # The quality.check search view exposes Quality Checks / Manufacturing Steps filters.
        inherit_view = self.env.ref(
            "quality_mrp_workorder.quality_check_view_search_inherit_wo"
        )
        self.assertIn("quality_checks", inherit_view.arch)
        self.assertIn("manufacturing_steps", inherit_view.arch)
        check_search_arch = self.env["quality.check"].get_view(view_type="search")["arch"]
        self.assertIn('name="quality_checks"', check_search_arch)
        self.assertIn('name="manufacturing_steps"', check_search_arch)
        # And the quality.point search view exposes Quality Points / Manufacturing Steps.
        point_inherit = self.env.ref("quality_mrp_workorder.quality_point_view_search_inherit_wo")
        self.assertIn("quality_points", point_inherit.arch)
        self.assertIn("manufacturing_steps", point_inherit.arch)
        point_search_arch = self.env["quality.point"].get_view(view_type="search")["arch"]
        self.assertIn('name="quality_points"', point_search_arch)
        self.assertIn('name="manufacturing_steps"', point_search_arch)
        # Default actions open with the Quality Points/Quality Checks filters active.
        ctx_eval_locals = {"active_id": 1, "active_ids": [1], "active_model": "mrp.production"}
        self.assertEqual(
            safe_eval(
                self.env.ref("quality_control.quality_point_action").context,
                ctx_eval_locals,
            ).get("search_default_quality_points"),
            1,
        )
        self.assertEqual(
            safe_eval(
                self.env.ref("quality_control.quality_check_action_main").context,
                ctx_eval_locals,
            ).get("search_default_quality_checks"),
            1,
        )
        self.assertEqual(
            safe_eval(
                self.env.ref("quality_mrp.quality_check_action_mo").context,
                ctx_eval_locals,
            ).get("search_default_quality_checks"),
            1,
        )

    def _create_measured_steps(self, bom, op):
        self.env["quality.point"].create(
            [
                {
                    "title": "Inspect Part",
                    "sequence": 10,
                    "operation_id": op.id,
                    "team_id": self.team.id,
                    "test_type_id": self.tt_pf.id,
                },
                {
                    "title": "Bore Diameter",
                    "sequence": 20,
                    "operation_id": op.id,
                    "team_id": self.team.id,
                    "test_type_id": self.tt_measure.id,
                    "norm": 50.0,
                    "norm_unit": "mm",
                    "tolerance_min": 49.0,
                    "tolerance_max": 51.0,
                    "failure_message": "<p>Move shaft to rework.</p>",
                },
            ]
        )
        mo = self._confirmed_mo(bom)
        wo = mo.workorder_ids[:1]
        return mo, wo, wo.check_ids.ordered_checks()

    def test_workorder_check_result_measure_pass_fail_and_failure_popup(self):
        bom, op = self._bom_with_operation()
        _mo, wo, steps = self._create_measured_steps(bom, op)
        check_pf, check_measure = steps
        self.assertEqual(wo.current_quality_check_id, check_pf)

        # Pass and advance: result is "passed", current check moves to the measure step.
        self.assertTrue(check_pf.action_pass_and_next())
        self.assertEqual(check_pf.quality_state, "pass")
        self.assertEqual(check_pf.result, "passed")
        self.assertEqual(wo.current_quality_check_id, check_measure)

        # Measurement within tolerance passes and formats "<value> <unit>".
        check_measure.write({"measure": 50.0})
        self.assertTrue(check_measure.do_measure())
        self.assertEqual(check_measure.quality_state, "pass")
        self.assertEqual(check_measure.result, "50 mm")

        # A fresh order exercises an out-of-tolerance measurement failure popup.
        bom2 = self.env["mrp.bom"].create(
            {"product_tmpl_id": self.product.product_tmpl_id.id, "product_qty": 1.0}
        )
        op2 = self.env["mrp.routing.workcenter"].create(
            {
                "name": "Torque Step 2",
                "bom_id": bom2.id,
                "workcenter_id": self.wc.id,
                "time_cycle_manual": 30.0,
            }
        )
        _mo2, _wo2, steps2 = self._create_measured_steps(bom2, op2)
        fail_check = steps2.filtered(lambda c: c.test_type == "measure")
        fail_check.write({"measure": 52.0})
        fail_action = fail_check.do_measure()
        self.assertEqual(fail_check.quality_state, "fail")
        self.assertEqual(fail_check.result, "52 mm")
        self.assertEqual(fail_check.measure_success, "fail")
        self.assertIsInstance(fail_action, dict)
        self.assertEqual(fail_action["res_model"], "quality.check.wizard")
        wizard = self.env["quality.check.wizard"].browse(fail_action["res_id"])
        self.assertIn("52.00", wizard.warning_message)
        self.assertIn("Move shaft to rework", wizard.failure_message)

        # The failed step does not get unlinked automatically (it belongs to a WO).
        self.assertTrue(fail_check.exists())

    def test_alert_carries_workorder_and_workcenter_and_buttons(self):
        bom, op = self._bom_with_operation()
        _mo, wo, steps = self._create_measured_steps(bom, op)
        check = steps[0]
        self.assertEqual(check.operation_id, op)
        action = wo.button_quality_alert()
        self.assertEqual(action["res_model"], "quality.alert")
        self.assertEqual(action["target"], "new")
        self.assertEqual(action["context"]["default_workorder_id"], wo.id)
        self.assertEqual(action["context"]["default_workcenter_id"], self.wc.id)
        self.assertEqual(action["context"]["default_production_id"], mo_id := wo.production_id.id)
        self.assertTrue(mo_id)
        self.assertTrue(action["context"]["discard_on_footer_button"])

        alert_action = check.do_alert()
        alert = self.env["quality.alert"].browse(alert_action["res_id"])
        self.assertEqual(alert.workorder_id, wo)
        self.assertEqual(alert.workcenter_id, self.wc)

        # MO-level quality_check_todo is not affected by WO-only checks.
        self.assertFalse(wo.production_id.quality_check_todo)
        # Passing one step leaves the work-order todo flag set while another is pending.
        check.do_pass()
        wo.invalidate_recordset(["quality_check_todo"])
        self.assertTrue(wo.quality_check_todo)
        # Passing every remaining step clears the work-order todo flag.
        for pending in wo.check_ids.filtered(lambda c: c.quality_state == "none"):
            pending.do_pass()
        wo.invalidate_recordset(["quality_check_todo"])
        self.assertFalse(wo.quality_check_todo)

    def test_workorder_report_and_check_views(self):
        bom, op = self._bom_with_operation()
        _mo, wo, steps = self._create_measured_steps(bom, op)
        check = steps[0]
        good_lot = self.env["stock.lot"].create(
            {"name": "GEAR-LOT-01", "product_id": self.product.id}
        )
        bad_lot = self.env["stock.lot"].create(
            {"name": "VALVE-LOT-99", "product_id": self.other_product.id}
        )
        check.lot_ids = [Command.set([good_lot.id, bad_lot.id])]
        self.env.company.external_report_layout_id = self.env.ref(
            "web.external_layout_standard"
        )
        html, _kind = self.env["ir.actions.report"]._render_qweb_html(
            "quality_control.report_quality_check", check.ids
        )
        rendered = html.decode()
        self.assertIn("GEAR-LOT-01", rendered)
        self.assertNotIn("VALVE-LOT-99", rendered)
        self.assertIn(wo.display_name, rendered)

        # Quality-check form shows Work Order Operation and hides picking fields.
        form_arch = self.env["quality.check"].get_view(view_type="form")["arch"]
        self.assertIn('name="operation_id"', form_arch)
        self.assertIn('name="workorder_id"', form_arch)
        self.assertIn('name="worksheet_document"', form_arch)
        self.assertIn("operation_id', '=', False", form_arch)
        # List/pivot/graph include the WO operation column/field.
        list_arch = self.env["quality.check"].get_view(view_type="list")["arch"]
        self.assertIn('name="operation_id"', list_arch)
        self.assertIn('name="workorder_id"', list_arch)
        self.assertIn(
            "finished_product_sequence",
            self.env["quality.check"].get_view(view_type="pivot")["arch"],
        )
        self.assertIn(
            "finished_product_sequence",
            self.env["quality.check"].get_view(view_type="graph")["arch"],
        )
        # Work order list shows a single Done/Finish button gated by pending steps.
        wo_list = self.env["mrp.workorder"].get_view(
            view_id=self.env.ref(
                "quality_mrp_workorder.mrp_production_workorder_tree_inherit_quality"
            ).id,
            view_type="list",
        )["arch"]
        self.assertIn("quality_check_todo", wo_list)
        self.assertIn('name="button_finish"', wo_list)
        self.assertIn("state != 'progress' or quality_check_todo", wo_list)
        self.assertIn("state != 'progress' or not quality_check_todo", wo_list)
