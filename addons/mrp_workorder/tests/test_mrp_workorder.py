# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64
import json

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import HttpCase, TransactionCase, tagged


def _sample_pdf_b64():
    raw = (
        b"%PDF-1.4\n1 0 obj<< /Type /Catalog /Pages 2 0 R >>endobj\n"
        b"2 0 obj<< /Type /Pages /Kids [3 0 R] /Count 1 >>endobj\n"
        b"3 0 obj<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 400] >>endobj\n"
        b"xref\n0 4\n0000000000 65535 f \n0000000009 00000 n \n"
        b"0000000058 00000 n \n0000000115 00000 n \n"
        b"trailer<< /Size 4 /Root 1 0 R >>\nstartxref\n187\n%%EOF\n"
    )
    return base64.b64encode(raw).decode("ascii")


def _sample_png_b64():
    # Minimal 1x1 PNG
    return (
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk"
        "+A8AAQUBAScY42YAAAAASUVORK5CYII="
    )


@tagged("post_install", "-at_install")
class TestMrpWorkorderBackend(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.company.id)], limit=1
        )
        cls.stock_loc = cls.warehouse.lot_stock_id

        # Enable work orders, timer, lots, byproducts on admin user
        groups = [
            cls.env.ref("mrp.group_mrp_routings"),
            cls.env.ref("mrp.group_mrp_byproducts"),
            cls.env.ref("stock.group_production_lot"),
            cls.env.ref("mrp_workorder.group_mrp_wo_shop_floor"),
            cls.env.ref("mrp_workorder.group_mrp_wo_tablet_timer"),
        ]
        for grp in groups:
            grp.sudo().write({"user_ids": [Command.link(cls.env.user.id)]})

        cls.emp_mitchell = cls.env.user.employee_id
        if not cls.emp_mitchell:
            cls.emp_mitchell = cls.env["hr.employee"].create(
                {
                    "name": "Mitchell Operator",
                    "user_id": cls.env.user.id,
                    "company_id": cls.company.id,
                    "barcode": "EMP-MITCHELL",
                    "hourly_cost": 45.0,
                }
            )
        else:
            cls.emp_mitchell.sudo().write(
                {
                    "barcode": "EMP-MITCHELL",
                    "hourly_cost": 45.0,
                    "pin": False,
                }
            )

        cls.emp_abigail = cls.env["hr.employee"].create(
            {
                "name": "Abigail Operator",
                "company_id": cls.company.id,
                "barcode": "EMP-ABIGAIL",
                "pin": "2468",
                "hourly_cost": 0.0,
            }
        )

        cls.wc_asm1 = cls.env["mrp.workcenter"].create(
            {
                "name": "Assembly 1",
                "code": "ASM1",
                "barcode": "WC-ASM1",
                "company_id": cls.company.id,
                "costs_hour": 30.0,
                "employee_costs_hour": 25.0,
            }
        )
        cls.wc_drill = cls.env["mrp.workcenter"].create(
            {
                "name": "Drill 1",
                "code": "DRL1",
                "barcode": "WC-DRL1",
                "company_id": cls.company.id,
                "employee_ids": [Command.set([cls.emp_mitchell.id])],
            }
        )

        cls.prod_table = cls.env["product.product"].create(
            {
                "name": "Workshop Table",
                "default_code": "WT-001",
                "is_storable": True,
                "tracking": "serial",
            }
        )
        cls.prod_top = cls.env["product.product"].create(
            {
                "name": "Table Top",
                "default_code": "WT-TOP",
                "barcode": "BAR-TOP-01",
                "is_storable": True,
                "tracking": "serial",
            }
        )
        cls.prod_leg = cls.env["product.product"].create(
            {
                "name": "Table Leg",
                "default_code": "WT-LEG",
                "barcode": "BAR-LEG-01",
                "is_storable": True,
            }
        )

        cls.lot_top_1 = cls.env["stock.lot"].create(
            {
                "name": "SN-TOP-001",
                "product_id": cls.prod_top.id,
                "company_id": cls.company.id,
            }
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.prod_top, cls.stock_loc, 1.0, lot_id=cls.lot_top_1
        )
        cls.env["stock.quant"]._update_available_quantity(cls.prod_leg, cls.stock_loc, 20.0)

        cls.bom = cls.env["mrp.bom"].create(
            {
                "product_tmpl_id": cls.prod_table.product_tmpl_id.id,
                "product_id": cls.prod_table.id,
                "product_qty": 1.0,
                "company_id": cls.company.id,
                "bom_line_ids": [
                    Command.create({"product_id": cls.prod_top.id, "product_qty": 1.0}),
                    Command.create({"product_id": cls.prod_leg.id, "product_qty": 4.0}),
                ],
            }
        )
        cls.top_line = cls.bom.bom_line_ids.filtered(lambda ln: ln.product_id == cls.prod_top)[:1]
        cls.leg_line = cls.bom.bom_line_ids.filtered(lambda ln: ln.product_id == cls.prod_leg)[:1]

        cls.op_asm = cls.env["mrp.routing.workcenter"].create(
            {
                "name": "Assembly",
                "bom_id": cls.bom.id,
                "workcenter_id": cls.wc_asm1.id,
                "time_cycle_manual": 60.0,
                "employee_ratio": 2.0,
            }
        )

        tt_reg = cls.env.ref("mrp_workorder.test_type_register_production")
        tt_pic = cls.env.ref("mrp_workorder.test_type_picture")
        tt_comp = cls.env.ref("mrp_workorder.test_type_register_consumed_materials")
        tt_instr = cls.env.ref("mrp_workorder.test_type_instructions")
        tt_print_lot = cls.env.ref("mrp_workorder.test_type_print_lot_label")

        cls.env["quality.point"].create(
            [
                {
                    "sequence": 10,
                    "title": "Generate Serial Number",
                    "operation_id": cls.op_asm.id,
                    "test_type_id": tt_reg.id,
                },
                {
                    "sequence": 20,
                    "title": "Picture of SN",
                    "operation_id": cls.op_asm.id,
                    "test_type_id": tt_pic.id,
                },
                {
                    "sequence": 30,
                    "title": "Register Table Top",
                    "operation_id": cls.op_asm.id,
                    "test_type_id": tt_comp.id,
                    "bom_line_id": cls.top_line.id,
                },
                {
                    "sequence": 40,
                    "title": "Fasten Legs",
                    "operation_id": cls.op_asm.id,
                    "test_type_id": tt_instr.id,
                    "note": "<p>Torque all bolts evenly.</p>",
                    "worksheet_document": _sample_pdf_b64(),
                    "worksheet_filename": "legs.pdf",
                },
                {
                    "sequence": 50,
                    "title": "Register Table Legs",
                    "operation_id": cls.op_asm.id,
                    "test_type_id": tt_comp.id,
                    "bom_line_id": cls.leg_line.id,
                },
                {
                    "sequence": 60,
                    "title": "Print Lot Label",
                    "operation_id": cls.op_asm.id,
                    "test_type_id": tt_print_lot.id,
                },
            ]
        )

    def _create_confirmed_mo(self):
        mo = self.env["mrp.production"].create(
            {
                "product_id": self.prod_table.id,
                "product_qty": 1.0,
                "bom_id": self.bom.id,
                "company_id": self.company.id,
                "priority": "1",
                "note": "<p>Inspect veneer finish before attaching legs.</p>",
            }
        )
        mo.action_confirm()
        mo.action_assign()
        return mo

    def test_01_manifest_light_groups_and_settings_constraints(self):
        mod = self.env["ir.module.module"].search([("name", "=", "mrp_workorder")], limit=1)
        self.assertTrue(mod)
        self.assertEqual(mod.license, "AGPL-3")
        self.assertTrue(mod.application)
        self.assertFalse(mod.to_buy)

        light_xids = self.env["res.groups"]._get_light_group_xmlids()
        self.assertIn("mrp_workorder.group_mrp_wo_shop_floor", light_xids)
        self.assertIn("mrp_workorder.group_mrp_wo_tablet_timer", light_xids)

        # A15: Non-positive card limit rejected
        with self.assertRaises(ValidationError):
            self.env["res.config.settings"].create({"wo_shop_floor_maximum_card_count": 0})
        with self.assertRaises(ValidationError):
            self.env["res.config.settings"].create({"wo_shop_floor_maximum_card_count": -5})

        # A15: Toggling By-Products syncs test_type_register_byproducts.active
        byprod_step = self.env.ref("mrp_workorder.test_type_register_byproducts")
        cfg_on = self.env["res.config.settings"].create(
            {
                "group_mrp_routings": True,
                "group_mrp_byproducts": True,
            }
        )
        cfg_on.set_values()
        self.assertTrue(byprod_step.sudo().active)

        cfg_off = self.env["res.config.settings"].create(
            {
                "group_mrp_routings": True,
                "group_mrp_byproducts": False,
            }
        )
        cfg_off.set_values()
        self.assertFalse(byprod_step.sudo().active)

        # Restore on
        self.env["res.config.settings"].create(
            {
                "group_mrp_routings": True,
                "group_mrp_byproducts": True,
            }
        ).set_values()
        self.bom.invalidate_recordset()
        self.assertEqual(self.bom.operation_count, 1)
        self.assertEqual(self.bom.quality_point_count, 6)

    def test_02_step_chain_creation_healing_and_error_guards(self):
        mo = self._create_confirmed_mo()
        wo = mo.workorder_ids[0]
        ordered = wo.check_ids.ordered_checks()
        self.assertEqual(len(ordered), 6)
        self.assertEqual(ordered[0].test_type, "register_production")
        self.assertEqual(wo.current_quality_check_id, ordered[0])

        # Verify chain links heal on middle unlink (R10)
        mid = ordered[3]
        prev_c, next_c = mid.previous_check_id, mid.next_check_id
        mid.unlink()
        self.assertEqual(prev_c.next_check_id, next_c)
        self.assertEqual(next_c.previous_check_id, prev_c)

        # A15: Finishing while picture/register_production/print_lot_label pending raises UserError
        self.emp_mitchell.login(set_in_session=True)
        with self.assertRaises(UserError):
            wo.with_context(mrp_display=True).do_finish()

        # A15: Picture step without uploaded image raises UserError
        pic_chk = wo.check_ids.filtered(lambda c: c.test_type == "picture")
        with self.assertRaises(UserError):
            pic_chk.action_next()

        # A15: Print Lot/SN Label without finished lot raises UserError
        print_chk = wo.check_ids.filtered(lambda c: c.test_type == "print_lot_label")
        with self.assertRaises(UserError):
            print_chk.action_print()

        # A15: Loading samples when MOs already exist raises UserError
        self.assertFalse(self.env["mrp.production"].can_load_samples())
        with self.assertRaises(UserError):
            self.env["mrp.production"].action_load_samples()

    def test_03_operator_session_pin_workcenter_restriction_and_costing(self):
        mo = self._create_confirmed_mo()
        wo = mo.workorder_ids[0]

        # PIN validation (A6)
        self.assertFalse(self.emp_abigail.login(pin="0000"))
        self.assertTrue(self.emp_abigail.login(pin="2468"))
        self.assertEqual(self.env["hr.employee"]._get_sf_session_owner_id(), self.emp_abigail.id)

        # Workcenter restriction (A7): Drill 1 allows only Mitchell
        wo_drill = self.env["mrp.workorder"].create(
            {
                "name": "Drill Holes",
                "production_id": mo.id,
                "workcenter_id": self.wc_drill.id,
                "uom_id": mo.uom_id.id,
                "duration_expected": 30.0,
            }
        )
        with self.assertRaises(UserError):
            wo_drill.with_context(mrp_display=True).button_start()

        # Start WO on Assembly 1 as Abigail (hourly_cost=0 -> fallback wc cost 25)
        wo.with_context(mrp_display=True).button_start()
        self.assertEqual(wo.state, "progress")
        self.assertIn(self.emp_abigail, wo.employee_ids)
        self.assertIn(self.emp_abigail, wo.employee_assigned_ids)
        self.assertEqual(wo.time_ids[:1].employee_cost, 25.0)

        # Expected operation cost includes employee_costs_hour * employee_ratio (R14)
        # 60m = 1h -> machine 30 + employee (25 * 2.0) = 80
        self.assertAlmostEqual(wo._compute_expected_operation_cost(), 80.0, places=2)

        # Deselecting operator stops active timers automatically (A6)
        self.emp_mitchell.set_employees_connected()
        self.assertNotIn(self.emp_abigail, wo.employee_ids)
        self.assertFalse(wo.time_ids.filtered(lambda t: not t.date_end))

        # No active owner raises UserError on start (A7)
        self.env["hr.employee"].remove_session_owner()
        with self.assertRaises(UserError):
            wo.with_context(mrp_display=True).button_start()

    def test_04_component_consumption_undo_time_routing_feedback_and_finish(self):
        mo = self._create_confirmed_mo()
        wo = mo.workorder_ids[0]
        self.emp_mitchell.login(set_in_session=True)
        wo.with_context(mrp_display=True).button_start()

        # Tracked component quant selection & line edit/remove (A10)
        top_chk = wo.check_ids.filtered(lambda c: c.component_id == self.prod_top)
        res = top_chk.move_id.get_quant_from_barcode("SN-TOP-001")
        self.assertEqual(res["lot_name"], "SN-TOP-001")
        self.assertEqual(top_chk.quality_state, "pass")
        ml = self.env["stock.move.line"].browse(res["move_line_id"])
        ml.action_apply_from_shop_floor(quantity=1.0)
        self.assertTrue(ml.picked)
        ml.action_remove_from_shop_floor()
        self.assertFalse(ml.exists())
        self.assertTrue(top_chk.move_id.picked)

        # Untracked component apply & undo (A10)
        leg_chk = wo.check_ids.filtered(lambda c: c.component_id == self.prod_leg)
        leg_chk.move_id.action_pass()
        self.assertEqual(leg_chk.quality_state, "pass")
        leg_chk.move_id.action_undo()
        self.assertEqual(leg_chk.quality_state, "none")
        self.assertFalse(leg_chk.move_id.picked)

        # Update employee time spent (A11)
        wo.set_employee_duration(self.emp_mitchell.id, 12.5)
        closed_m, open_m = wo.get_employee_duration(self.emp_mitchell.id)
        self.assertAlmostEqual(closed_m + open_m, 12.5, places=1)

        # Additional Work Order routing wizard (A11)
        add_wiz = self.env["mrp_production.additional.workorder"].create(
            {
                "production_id": mo.id,
                "name": "Final Inspection",
                "blocked_by_workorder_id": wo.id,
                "workcenter_id": self.wc_drill.id,
                "duration_expected": 15.0,
            }
        )
        add_wiz.add_workorder()
        added_wo = mo.workorder_ids.filtered(lambda w: w.name == "Final Inspection")
        self.assertTrue(added_wo)
        self.assertIn(wo, added_wo.blocked_by_workorder_ids)

        # Instruction feedback loop to BOM chatter (A11 / R16)
        instr_chk = wo.check_ids.filtered(lambda c: c.test_type == "instructions")
        msg_before = len(self.bom.message_ids)
        prop = self.env["propose.change"].create(
            {
                "workorder_id": wo.id,
                "step_id": instr_chk.id,
                "change_type": "update_step",
                "title": "Fasten Legs Tightly",
                "note": "<p>Use torque wrench at 15 Nm.</p>",
                "comment": "Prevents wobble after shipping.",
            }
        )
        prop.process()
        self.assertEqual(instr_chk.title, "Fasten Legs Tightly")
        plm_bridge = self.env["ir.module.module"].sudo().search_count(
            [("name", "=", "mrp_workorder_plm"), ("state", "=", "installed")]
        )
        if plm_bridge:
            ecos = self.env["mrp.eco"].sudo().search([("bom_id", "=", self.bom.id)])
            self.assertTrue(ecos and ecos.mapped("message_ids"))
        else:
            self.assertGreater(len(self.bom.message_ids), msg_before)

        # Complete remaining required steps and finish (A12 / R12 / R13)
        fin_lot = self.env["stock.lot"].create(
            {
                "name": "SN-TABLE-001",
                "product_id": self.prod_table.id,
                "company_id": self.company.id,
            }
        )
        mo.lot_producing_ids = [Command.set([fin_lot.id])]
        wo.qty_produced = 1.0
        wo.set_qty_producing()

        pic_chk = wo.check_ids.filtered(lambda c: c.test_type == "picture")
        pic_chk.write({"picture": _sample_png_b64()})
        pic_chk.action_next()

        print_chk = wo.check_ids.filtered(lambda c: c.test_type == "print_lot_label")
        label_action = print_chk.action_print()
        self.assertIsInstance(label_action, dict)
        self.assertEqual(print_chk.quality_state, "pass")

        wo.with_context(mrp_display=True).do_finish()
        self.assertEqual(wo.state, "done")

        # Instant finish with zero productivity records default duration_expected log (R13)
        added_wo.with_context(mrp_display=True).do_finish()
        self.assertEqual(added_wo.state, "done")
        self.assertTrue(added_wo.time_ids)
        self.assertAlmostEqual(sum(added_wo.time_ids.mapped("duration")), 15.0, places=1)

    def test_04b_partial_backorder_multi_wo_and_sidebar_color(self):
        # Verify sidebar active workcenter color matches topbar formula (F2)
        self.emp_mitchell.login(False, True)
        mo_color = self._create_confirmed_mo()
        mo_color.workorder_ids[:1].with_context(mrp_display=True).button_start()
        roster = self.env["hr.employee"].get_all_employees()
        active_wcs = roster["admin"]["workcenters"]
        self.assertTrue(active_wcs)
        expected_color = ((self.wc_asm1.id - 1) % 11) + 1
        self.assertEqual(active_wcs[0]["color"], expected_color)
        mo_color.workorder_ids[:1].stop_employee([self.emp_mitchell.id])

        # Verify partial backorder on a 2-WO MO under 'ask' policy (F4)
        mrp_pt = self.env["stock.picking.type"].search(
            [("code", "=", "mrp_operation"), ("company_id", "=", self.company.id)], limit=1
        )
        mrp_pt.create_backorder = "ask"

        prod_part = self.env["product.product"].create(
            {"name": "Multi-Op Frame", "is_storable": True}
        )
        bom2 = self.env["mrp.bom"].create(
            {
                "product_tmpl_id": prod_part.product_tmpl_id.id,
                "product_id": prod_part.id,
                "product_qty": 1.0,
                "company_id": self.company.id,
            }
        )
        op1 = self.env["mrp.routing.workcenter"].create(
            {
                "name": "Step 1 Cut",
                "bom_id": bom2.id,
                "workcenter_id": self.wc_asm1.id,
                "sequence": 10,
                "time_cycle_manual": 20.0,
            }
        )
        self.env["mrp.routing.workcenter"].create(
            {
                "name": "Step 2 Finish",
                "bom_id": bom2.id,
                "workcenter_id": self.wc_drill.id,
                "sequence": 20,
                "time_cycle_manual": 20.0,
            }
        )
        self.env["quality.point"].create(
            {
                "title": "Cut inspection",
                "operation_id": op1.id,
                "test_type_id": self.env.ref("mrp_workorder.test_type_instructions").id,
            }
        )
        mo2 = self.env["mrp.production"].create(
            {
                "product_id": prod_part.id,
                "product_qty": 4.0,
                "bom_id": bom2.id,
                "picking_type_id": mrp_pt.id,
                "company_id": self.company.id,
            }
        )
        mo2.action_confirm()
        wo_cut = mo2.workorder_ids.filtered(lambda w: w.name == "Step 1 Cut")[:1]
        wo_fin = mo2.workorder_ids.filtered(lambda w: w.name == "Step 2 Finish")[:1]
        wo_cut.with_context(mrp_display=True).button_start()
        wo_cut.qty_produced = 2.0

        # Finishing partial Step 1 returns the backorder wizard with Shop Floor context
        wiz_action = wo_cut.with_context(mrp_display=True).do_finish()
        self.assertIsInstance(wiz_action, dict)
        self.assertEqual(wiz_action.get("res_model"), "mrp.production.backorder")

        wiz_ctx = wiz_action.get("context") or {}
        self.assertEqual(wiz_ctx.get("sf_workorder_id"), wo_cut.id)
        wiz = self.env["mrp.production.backorder"].with_context(**wiz_ctx).create({})
        close_res = wiz.action_backorder()
        # Must stay inside Shop Floor (act_window_close), NOT eject
        self.assertEqual(close_res.get("type"), "ir.actions.act_window_close")
        # Step 1 is done, Step 2 remains OPEN/READY for the 2-unit batch (NOT done!)
        self.assertEqual(wo_cut.state, "done")
        self.assertNotEqual(wo_fin.state, "done")
        self.assertEqual(mo2.product_qty, 2.0)
        # Backorder -002 created for remaining 2 units with checks instantiated
        backorder = mo2.production_group_id.production_ids - mo2
        self.assertEqual(len(backorder), 1)
        self.assertEqual(backorder.product_qty, 2.0)
        bo_cut = backorder.workorder_ids.filtered(lambda w: w.name == "Step 1 Cut")[:1]
        self.assertTrue(bo_cut.check_ids)

    def test_a13_gantt_undo_and_rollback_exact_dates(self):
        """A13: Gantt undo/rollback drop only sub-second date diffs and keep exact dates."""
        from odoo import fields  # noqa: PLC0415

        mo = self._create_confirmed_mo()
        wo = mo.workorder_ids[0]
        wo.write(
            {
                "date_start": "2030-06-11 08:00:00",
                "date_finished": "2030-06-11 09:00:00",
            }
        )
        orig_start, orig_finish = wo.date_start, wo.date_finished
        self.assertEqual(orig_start, fields.Datetime.to_datetime("2030-06-11 08:00:00"))
        self.assertEqual(orig_finish, fields.Datetime.to_datetime("2030-06-11 09:00:00"))

        # Shorten the end manually (resize), then undo with the original dates carrying
        # fractional seconds that differ from the stored value by less than one second.
        wo.write({"date_finished": "2030-06-11 08:30:00"})
        undo_dates = {
            "date_start": "2030-06-11 08:00:00",
            "date_finished": "2030-06-11 09:00:00",
        }
        wo.gantt_undo_drag_drop("reschedule", undo_dates)
        wo.invalidate_recordset(["date_start", "date_finished"])
        self.assertEqual(wo.date_start, orig_start)
        self.assertEqual(wo.date_finished, orig_finish)

        # Sub-second differences (fractional payload) are dropped within the one-second tolerance.
        payload_frac = wo._web_gantt_get_undo_vals(
            {
                "date_start": "2030-06-11 08:00:00.400",
                "date_finished": "2030-06-11 09:00:00.600",
            }
        )
        self.assertEqual(
            payload_frac,
            {
                "date_start": "2030-06-11 08:00:00.400",
                "date_finished": "2030-06-11 09:00:00.600",
            },
        )

        # A move that changes dates by more than one second keeps both date keys.
        wo.write({"date_start": "2030-06-12 08:00:00", "date_finished": "2030-06-12 09:00:00"})
        wo.gantt_undo_drag_drop("reschedule", undo_dates)
        wo.invalidate_recordset(["date_start", "date_finished"])
        self.assertEqual(wo.date_start, orig_start)
        self.assertEqual(wo.date_finished, orig_finish)

        # Only the date key within one second is dropped; the other date is still written.
        wo.write({"date_finished": "2030-06-11 10:00:00"})
        payload = wo._web_gantt_get_undo_vals(
            {"date_start": "2030-06-11 08:00:00.200", "date_finished": "2030-06-11 09:00:00"}
        )
        self.assertNotIn("date_start", payload)
        self.assertIn("date_finished", payload)

        # Non-date keys are always kept; nothing-left -> original value set unchanged.
        wo.write({"date_finished": "2030-06-11 09:00:00"})
        payload = wo._web_gantt_get_undo_vals(
            {
                "date_start": "2030-06-11 08:00:00",
                "date_finished": "2030-06-11 09:00:00",
                "sequence": 77,
                "name": "Renamed",
            }
        )
        self.assertEqual(payload, {"sequence": 77, "name": "Renamed"})
        untouched = {"date_start": "2030-06-11 08:00:00", "date_finished": "2030-06-11 09:00:00"}
        self.assertEqual(wo._web_gantt_get_undo_vals(untouched), untouched)
        non_date = {"sequence": 42, "name": "Only non-date"}
        self.assertEqual(wo._web_gantt_get_undo_vals(non_date), non_date)

        # Rollback of a reschedule uses the same helper per work order (string or int keys).
        wo.write({"date_start": "2030-06-13 08:00:00", "date_finished": "2030-06-13 09:00:00"})
        wo.action_rollback_scheduling(
            {
                str(wo.id): {
                    "date_start": "2030-06-11 08:00:00",
                    "date_finished": "2030-06-11 09:00:00",
                }
            }
        )
        wo.invalidate_recordset(["date_start", "date_finished"])
        self.assertEqual(wo.date_start, orig_start)
        self.assertEqual(wo.date_finished, orig_finish)
        wo.write({"date_start": "2030-06-14 08:00:00", "date_finished": "2030-06-14 09:00:00"})
        wo.action_rollback_scheduling(
            {
                wo.id: {
                    "date_start": "2030-06-11 08:00:00",
                    "date_finished": "2030-06-11 09:00:00",
                }
            }
        )
        wo.invalidate_recordset(["date_start", "date_finished"])
        self.assertEqual(wo.date_start, orig_start)
        self.assertEqual(wo.date_finished, orig_finish)
        self.assertAlmostEqual(
            fields.Datetime.to_datetime(wo.date_finished)
            - fields.Datetime.to_datetime(wo.date_start),
            orig_finish - orig_start,
        )

    def test_a14_copied_work_order_check_joins_chain(self):
        """A14: copying a work-order check inserts the copy after the original in the chain."""
        mo = self._create_confirmed_mo()
        wo = mo.workorder_ids[0]
        self.assertEqual(len(wo.check_ids), 6)
        # Copying the last check (no next neighbour) places the copy right after it.
        original = wo.check_ids.ordered_checks()[-1]

        copy = original.copy()
        self.assertEqual(original.next_check_id, copy)
        self.assertEqual(copy.previous_check_id, original)
        self.assertFalse(copy.next_check_id)

        # Copying a check in the middle of a chain places it directly after the original and
        # deleting the copy repairs the chain.
        middle = wo.check_ids.ordered_checks()[2]
        middle_next = middle.next_check_id
        middle_copy = middle.copy()
        self.assertEqual(middle.next_check_id, middle_copy)
        self.assertEqual(middle_copy.previous_check_id, middle)
        self.assertEqual(middle_copy.next_check_id, middle_next)
        self.assertEqual(middle_next.previous_check_id, middle_copy)
        middle_copy.unlink()
        self.assertEqual(middle.next_check_id, middle_next)
        self.assertEqual(middle_next.previous_check_id, middle)

        # A check with no work order and no chain neighbour stays unchained on copy.
        standalone = self.env["quality.check"].create(
            {
                "title": "A14 Standalone",
                "test_type_id": self.env.ref("quality.test_type_passfail").id,
            }
        )
        standalone.previous_check_id = False
        standalone.next_check_id = False
        standalone_copy = standalone.copy()
        self.assertFalse(standalone_copy.workorder_id)
        self.assertFalse(standalone_copy.previous_check_id)
        self.assertFalse(standalone_copy.next_check_id)
        self.assertFalse(standalone.next_check_id)

    def test_a15_new_operation_step_sequence_and_chain(self):
        """A15: a new operation step takes the next operation sequence and chains after current."""
        op = self.op_asm
        # Existing operation point at sequence 20 -> next new sequence is 30.
        self.env["quality.point"].create(
            {
                "title": "A15 Existing 20",
                "sequence": 20,
                "operation_id": op.id,
                "test_type_id": self.env.ref("mrp_workorder.test_type_instructions").id,
            }
        )
        defaults = self.env["quality.point"].with_context(default_operation_id=op.id).default_get(
            ["sequence", "operation_id", "title"]
        )
        self.assertEqual(defaults.get("sequence"), 70)  # highest in fixture is 60 -> 70

        # A separate BoM whose operation has no quality point -> next sequence is 10.
        empty_prod = self.env["product.product"].create(
            {"name": "A15 Empty Op Product", "is_storable": True}
        )
        empty_bom = self.env["mrp.bom"].create(
            {
                "product_tmpl_id": empty_prod.product_tmpl_id.id,
                "product_qty": 1.0,
                "company_id": self.company.id,
            }
        )
        op_empty = self.env["mrp.routing.workcenter"].create(
            {
                "name": "A15 Empty Op",
                "bom_id": empty_bom.id,
                "workcenter_id": self.wc_drill.id,
                "time_cycle_manual": 10.0,
            }
        )
        defaults_empty = self.env["quality.point"].with_context(
            default_operation_id=op_empty.id
        ).default_get(["sequence", "operation_id", "title"])
        self.assertEqual(defaults_empty.get("sequence"), 10)

        # Add a Step flow: new check inserted after the current check.
        mo = self._create_confirmed_mo()
        wo = mo.workorder_ids[0]
        current = wo.current_quality_check_id
        self.assertTrue(current)
        new_chk = self.env["quality.check"].create(
            {
                "workorder_id": wo.id,
                "title": "A15 Add Step",
                "test_type_id": self.env.ref("quality.test_type_passfail").id,
            }
        )
        new_chk.add_check_in_chain()
        self.assertEqual(current.next_check_id, new_chk)
        self.assertEqual(new_chk.previous_check_id, current)

    def test_show_shopfloor_demo_sheet_flag(self):
        """R20: demo-sheet flag is computed from routings and demo data existence."""
        cfg_on = self.env["res.config.settings"].create({"group_mrp_routings": True})
        cfg_off = self.env["res.config.settings"].create({"group_mrp_routings": False})
        demo_modules = self.env["ir.module.module"].sudo().search_count(
            [("demo", "=", True), ("state", "=", "installed")]
        )
        self.assertEqual(cfg_on.show_shopfloor_demo_sheet, bool(demo_modules))
        self.assertFalse(cfg_off.show_shopfloor_demo_sheet)
        view = self.env.ref("mrp_workorder.view_sf_res_config_settings_form")
        self.assertIn("show_shopfloor_demo_sheet", view.arch_db)

    def test_publisher_activity_filters_include_assigned_employees(self):
        """R21: publisher activity filters count work-order assigned employees."""
        from odoo.tools import SQL  # noqa: PLC0415

        contract = self.env["publisher_warranty.contract"]
        filters = contract._get_activity_filters()
        self.assertTrue(filters)
        joined = " ".join(str(f) for f in filters)
        self.assertIn("mrp_workorder_assigned_employee_rel", joined)
        self.assertIsInstance(filters[-1], SQL)
        self.assertIn("employee", joined)


@tagged("post_install", "-at_install")
class TestMrpWorkorderUI(HttpCase):
    def _setup_ui_data(self):
        company = self.env.company
        warehouse = self.env["stock.warehouse"].search([("company_id", "=", company.id)], limit=1)
        stock_loc = warehouse.lot_stock_id

        admin = self.env.ref("base.user_admin")
        for xid in (
            "mrp.group_mrp_routings",
            "mrp.group_mrp_byproducts",
            "stock.group_production_lot",
            "mrp_workorder.group_mrp_wo_shop_floor",
            "mrp_workorder.group_mrp_wo_tablet_timer",
        ):
            self.env.ref(xid).sudo().write({"user_ids": [Command.link(admin.id)]})

        emp_admin = admin.employee_id
        if not emp_admin:
            emp_admin = self.env["hr.employee"].create(
                {
                    "name": "Mitchell Admin",
                    "user_id": admin.id,
                    "company_id": company.id,
                    "barcode": "EMP-UI-ADMIN",
                }
            )
        else:
            emp_admin.sudo().write({"pin": False, "barcode": "EMP-UI-ADMIN"})

        self.env["hr.employee"].create(
            {
                "name": "Abigail Peterson",
                "company_id": company.id,
                "barcode": "EMP-UI-ABI",
            }
        )

        wc1 = self.env["mrp.workcenter"].create(
            {
                "name": "SF Assembly 1",
                "code": "SFASM1",
                "barcode": "WC-UI-ASM1",
                "company_id": company.id,
            }
        )
        wc2 = self.env["mrp.workcenter"].create(
            {
                "name": "SF Drill 1",
                "code": "SFDRL1",
                "barcode": "WC-UI-DRL1",
                "company_id": company.id,
            }
        )
        wc3 = self.env["mrp.workcenter"].create(
            {
                "name": "SF Assembly 2",
                "code": "SFASM2",
                "barcode": "WC-UI-ASM2",
                "company_id": company.id,
            }
        )
        # Block Drill 1 so blocked danger tab is exercised
        block_loss = self.env["mrp.workcenter.productivity.loss"].search(
            [("loss_type", "not in", ("productive", "performance"))], limit=1
        )
        if block_loss:
            self.env["mrp.workcenter.productivity"].create(
                {
                    "workcenter_id": wc2.id,
                    "loss_id": block_loss.id,
                    "description": "Maintenance hold",
                    "company_id": company.id,
                }
            )

        prod_table = self.env["product.product"].create(
            {
                "name": "Table",
                "default_code": "FURN_9666",
                "is_storable": True,
                "tracking": "serial",
            }
        )
        prod_top = self.env["product.product"].create(
            {
                "name": "Table Head",
                "default_code": "FURN_8522",
                "is_storable": True,
                "tracking": "serial",
            }
        )
        prod_leg = self.env["product.product"].create(
            {
                "name": "Table Legs",
                "default_code": "FURN_2333",
                "is_storable": True,
            }
        )
        lot_top = self.env["stock.lot"].create(
            {
                "name": "SN-TOP-001",
                "product_id": prod_top.id,
                "company_id": company.id,
            }
        )
        self.env["stock.quant"]._update_available_quantity(prod_top, stock_loc, 1.0, lot_id=lot_top)
        self.env["stock.quant"]._update_available_quantity(prod_leg, stock_loc, 12.0)

        bom = self.env["mrp.bom"].create(
            {
                "product_tmpl_id": prod_table.product_tmpl_id.id,
                "product_id": prod_table.id,
                "product_qty": 1.0,
                "company_id": company.id,
                "bom_line_ids": [
                    Command.create({"product_id": prod_top.id, "product_qty": 1.0}),
                    Command.create({"product_id": prod_leg.id, "product_qty": 4.0}),
                ],
            }
        )
        top_line = bom.bom_line_ids.filtered(lambda ln: ln.product_id == prod_top)[:1]
        leg_line = bom.bom_line_ids.filtered(lambda ln: ln.product_id == prod_leg)[:1]
        op = self.env["mrp.routing.workcenter"].create(
            {
                "name": "Assembly",
                "bom_id": bom.id,
                "workcenter_id": wc1.id,
                "time_cycle_manual": 120.0,
            }
        )
        self.env["quality.point"].create(
            [
                {
                    "sequence": 10,
                    "title": "Generate Serial Number",
                    "operation_id": op.id,
                    "test_type_id": self.env.ref("mrp_workorder.test_type_register_production").id,
                    "note": "<p>Assign a serial number to the table.</p>",
                },
                {
                    "sequence": 20,
                    "title": "Picture of the SN",
                    "operation_id": op.id,
                    "test_type_id": self.env.ref("mrp_workorder.test_type_picture").id,
                },
                {
                    "sequence": 30,
                    "title": "Component Registration: Table Head",
                    "operation_id": op.id,
                    "test_type_id": self.env.ref(
                        "mrp_workorder.test_type_register_consumed_materials"
                    ).id,
                    "bom_line_id": top_line.id,
                    "note": "<p>Scan the serial number of the table head.</p>",
                },
                {
                    "sequence": 40,
                    "title": "Choice of screwdriver",
                    "operation_id": op.id,
                    "test_type_id": self.env.ref("mrp_workorder.test_type_instructions").id,
                    "note": "<p>Select the right driver head before assembly.</p>",
                    "worksheet_document": _sample_pdf_b64(),
                    "worksheet_filename": "driver.pdf",
                },
                {
                    "sequence": 50,
                    "title": "Component Registration: Table Legs",
                    "operation_id": op.id,
                    "test_type_id": self.env.ref(
                        "mrp_workorder.test_type_register_consumed_materials"
                    ).id,
                    "bom_line_id": leg_line.id,
                },
                {
                    "sequence": 60,
                    "title": "Print Labels",
                    "operation_id": op.id,
                    "test_type_id": self.env.ref("mrp_workorder.test_type_print_product_label").id,
                },
            ]
        )

        mo = self.env["mrp.production"].create(
            {
                "product_id": prod_table.id,
                "product_qty": 1.0,
                "bom_id": bom.id,
                "company_id": company.id,
                "priority": "1",
                "note": "<p>Inspect veneer finish before attaching legs.</p>",
            }
        )
        mo.action_confirm()
        mo.action_assign()
        mo.workorder_ids.write({"employee_assigned_ids": [Command.link(emp_admin.id)]})
        return mo, wc1, wc2, wc3

    def test_05_http_demo_banner_security_and_pdfs(self):
        # Test PDF routes
        self.authenticate("admin", "admin")
        r_demo = self.url_open("/mrp_workorder/pdf/demo_sheet")
        self.assertEqual(r_demo.status_code, 200)
        self.assertTrue(r_demo.content.startswith(b"%PDF-"))

        r_cmd = self.url_open("/mrp_workorder/pdf/barcode_commands")
        self.assertEqual(r_cmd.status_code, 200)
        self.assertTrue(r_cmd.content.startswith(b"%PDF-"))

        # Test A15: dismissal endpoint returns 404 for user without group_mrp_wo_shop_floor
        self.env["res.users"].create(
            {
                "name": "Portal No ShopFloor",
                "login": "portal_no_sf",
                "password": "portal_no_sf",
                "group_ids": [Command.set([self.env.ref("base.group_portal").id])],
            }
        )
        self.authenticate("portal_no_sf", "portal_no_sf")
        resp = self.url_open(
            "/mrp_workorder/rid_of_message_demo_barcodes",
            data=json.dumps({"jsonrpc": "2.0", "method": "call", "params": {}}),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(resp.status_code, 404)

    def test_06_headless_chrome_shop_floor_walkthrough(self):
        self._setup_ui_data()
        self.browser_js(
            "/odoo/shop-floor",
            """
            (async () => {
                // Ensure clean localStorage for onboarding test (A1)
                for (const k of Object.keys(localStorage)) {
                    if (k.startsWith("complete_sf_")) localStorage.removeItem(k);
                }
                const waitFor = async (sel, ms = 15000) => {
                    const end = Date.now() + ms;
                    while (Date.now() < end) {
                        const el = document.querySelector(sel);
                        if (el) return el;
                        await new Promise((r) => setTimeout(r, 100));
                    }
                    throw new Error("Timed out waiting for " + sel);
                };

                const waitGone = async (sel, ms = 10000) => {
                    const end = Date.now() + ms;
                    while (Date.now() < end) {
                        if (!document.querySelector(sel)) return;
                        await new Promise((r) => setTimeout(r, 80));
                    }
                    throw new Error("Timed out waiting for removal of " + sel);
                };

                await waitFor(".o_sf_root");
                // If onboarding rendered, click Activate your Work Centers and select workcenters
                const onboardBtn = document.querySelector(".o_sf_onboarding_cta_bar button");
                if (onboardBtn) {
                    onboardBtn.click();
                    await waitFor(".o_sf_wc_tile");
                    document.querySelectorAll(".o_sf_wc_tile").forEach((t) => {
                        if (t.textContent.includes("SF ")) t.click();
                    });
                    document.querySelector(".o_sf_modal_footer .o_sf_btn_primary").click();
                    await waitGone(".o_sf_modal");
                }

                // A2: Verify Overview tab, blocked workcenter tab, operator sidebar, MO cards
                await waitFor(".o_sf_sidebar .o_sf_operator_row");
                await waitFor(".o_sf_grid .o_sf_card");
                const blockedTab = document.querySelector(".o_sf_tab_btn.o_sf_tab_blocked");
                if (!blockedTab) {
                    throw new Error("Expected blocked workcenter tab styled with o_sf_tab_blocked");
                }

                // F1: Resizing to tablet (1024px) after onboarding collapses tabs into '+'
                const sfRoot = document.querySelector(".o_sf_root");
                sfRoot.style.width = "1024px";
                window.dispatchEvent(new Event("resize"));
                await waitFor(".o_sf_overflow_btn");
                sfRoot.style.width = "";
                window.dispatchEvent(new Event("resize"));
                await waitGone(".o_sf_overflow_btn");

                // A3: Switch to SF Assembly 1 workcenter tab
                const asmTab = Array.from(document.querySelectorAll(".o_sf_tab_btn"))
                    .find((b) => b.textContent.includes("SF Assembly 1"));
                if (!asmTab) throw new Error("SF Assembly 1 tab missing");
                asmTab.click();
                await waitFor(".o_sf_btn_start");

                // A4: Start card -> active-teal running header + PAUSE + sidebar active pill
                document.querySelector(".o_sf_btn_start").click();
                await waitFor(".o_sf_card_header_running .o_sf_btn_pause");
                await waitFor(".o_sf_operator_wc_line .o_sf_operator_minutes");

                // A6: Open Select Operators modal
                document.querySelector(".o_sf_btn_sidebar_add").click();
                await waitFor(".o_sf_op_toggle_btn");
                document.querySelector(".o_sf_modal_footer .o_sf_btn_primary").click();
                await waitGone(".o_sf_modal");

                // A9: Open Instructions fullscreen PDF modal
                const infoBtn = document.querySelector(
                    '.o_sf_step_actions button[title="Instructions"]'
                );
                if (!infoBtn) throw new Error("Instruction info button missing");
                infoBtn.click();
                await waitFor(".o_sf_modal_fs");
                document.querySelector(".o_sf_modal_header .o_sf_icon_btn").click();
                await waitGone(".o_sf_modal");

                // A8: Open Card Options modal and verify 2-col tiles + Block button
                const optBtn = document.querySelector('.o_sf_card_footer button[title="Options"]');
                if (!optBtn) throw new Error("Options button missing");
                optBtn.click();
                await waitFor(".o_sf_options_grid .o_sf_option_tile");
                if (!document.querySelector(".o_sf_option_block_btn")) {
                    throw new Error("Expected Block button in Options modal");
                }
                document.querySelector(".o_sf_modal_header .o_sf_icon_btn").click();
                await waitGone(".o_sf_modal");

                // A9: Open Register Production dialog
                const regStep = Array.from(document.querySelectorAll(".o_sf_step_label"))
                    .find((el) => el.textContent.includes("Generate Serial Number"));
                if (!regStep) throw new Error("Register Production step missing");
                regStep.click();
                await waitFor(".o_sf_reg_grid");
                document.querySelector(".o_sf_modal_header .o_sf_icon_btn").click();
                await waitGone(".o_sf_modal");

                console.log("test successful");
            })().catch((e) => { console.error(e); });
            """,
            login="admin",
            timeout=90,
        )

    def test_07_dark_theme_shop_floor_surfaces(self):
        self._setup_ui_data()
        admin = self.env.ref("base.user_admin")
        settings = self.env["res.users.settings"]._find_or_create_for_user(admin)
        prev_scheme = settings.color_scheme
        settings.color_scheme = "dark"
        self.addCleanup(lambda: setattr(settings, "color_scheme", prev_scheme))

        self.browser_js(
            "/odoo/shop-floor",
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
                await waitFor(".o_sf_root");
                const onboardBtn = document.querySelector(".o_sf_onboarding_cta_bar button");
                if (onboardBtn) {
                    onboardBtn.click();
                    await waitFor(".o_sf_wc_tile");
                    document.querySelectorAll(".o_sf_wc_tile").forEach((t) => {
                        if (t.textContent.includes("SF ")) t.click();
                    });
                    document.querySelector(".o_sf_modal_footer .o_sf_btn_primary").click();
                }
                await waitFor(".o_sf_grid .o_sf_card");
                const checkDark = (sel) => {
                    const el = document.querySelector(sel);
                    if (!el) throw new Error("Missing element: " + sel);
                    const bg = getComputedStyle(el).backgroundColor;
                    const m = bg.match(/rgba?\\((\\d+),\\s*(\\d+),\\s*(\\d+)/);
                    if (!m) throw new Error("Unparseable bg for " + sel + ": " + bg);
                    const [r, g, b] = [Number(m[1]), Number(m[2]), Number(m[3])];
                    if (r > 70 || g > 70 || b > 80) {
                        throw new Error("Light surface leaked on " + sel + ": " + bg);
                    }
                };
                checkDark(".o_sf_root");
                checkDark(".o_sf_topbar");
                checkDark(".o_sf_sidebar");
                checkDark(".o_sf_card");
                console.log("test successful");
            })().catch((e) => { console.error(e); });
            """,
            login="admin",
            timeout=90,
        )

    def test_a16_overview_produce_footer_and_menu_focus(self):
        """A16: Produce footer only on orders without work orders; menu closes before its action."""
        mo, wc1, _wc2, _wc3 = self._setup_ui_data()
        # Force auto-close on the MO's operation type so the footer rule is exercised.
        mo.picking_type_id.auto_close_production = True
        company = self.env.company
        # A second confirmed order with no work orders (auto-closing operation type).
        prod_no_wo = self.env["product.product"].create(
            {"name": "A16 No-WO Product", "is_storable": True}
        )
        bom_no_wo = self.env["mrp.bom"].create(
            {
                "product_tmpl_id": prod_no_wo.product_tmpl_id.id,
                "product_id": prod_no_wo.id,
                "product_qty": 1.0,
                "company_id": company.id,
            }
        )
        mo_no_wo = self.env["mrp.production"].create(
            {
                "product_id": prod_no_wo.id,
                "product_qty": 1.0,
                "bom_id": bom_no_wo.id,
                "company_id": company.id,
            }
        )
        mo_no_wo.action_confirm()
        self.assertFalse(mo_no_wo.workorder_ids)
        self.assertTrue(mo.workorder_ids)

        self.browser_js(
            "/odoo/shop-floor",
            """
            (async () => {
                const waitFor = async (pred, ms = 20000) => {
                    const end = Date.now() + ms;
                    while (Date.now() < end) {
                        try { if (pred()) return; } catch (e) {}
                        await new Promise((r) => setTimeout(r, 100));
                    }
                    throw new Error("timeout");
                };
                await waitFor(() => document.querySelector(".o_sf_root"));
                const onboardBtn = document.querySelector(".o_sf_onboarding_cta_bar button");
                if (onboardBtn) {
                    onboardBtn.click();
                    await waitFor(() => document.querySelector(".o_sf_wc_tile"));
                    document.querySelectorAll(".o_sf_wc_tile").forEach((t) => {
                        if (t.textContent.includes("SF ")) t.click();
                    });
                    document.querySelector(".o_sf_modal_footer .o_sf_btn_primary").click();
                    await waitFor(() => !document.querySelector(".o_sf_modal"));
                }
                await waitFor(() => document.querySelectorAll(".o_sf_grid .o_sf_card").length >= 2);
                const cards = [...document.querySelectorAll(".o_sf_grid .o_sf_card")];
                // The order with a work order (Table) has no Produce footer; the order
                // without work orders shows Produce.
                const noWoCard = cards.find((c) =>
                    (c.textContent || "").includes("A16 No-WO Product")
                );
                if (!noWoCard) throw new Error("no-work-order card missing");
                const noWoFooter = noWoCard.querySelector(".o_sf_card_footer");
                if (!noWoFooter || !noWoFooter.textContent.includes("Produce")) {
                    throw new Error("no-work-order card should show Produce");
                }
                const woCard = cards.find((c) =>
                    (c.textContent || "").includes("Table") && c.querySelector(".o_sf_mo_wo_row")
                );
                if (!woCard) throw new Error("work-order card missing");
                const woFooter = woCard.querySelector(".o_sf_card_footer");
                if (woFooter && woFooter.textContent.includes("Produce")) {
                    throw new Error("order with work orders must not show Produce footer");
                }
                // Menu closes before its backend action: open the Options modal of the WO
                // card, open the Manufacturing Order, and check the modal is gone and the
                // form opened.
                const asmTab = [...document.querySelectorAll(".o_sf_tab_btn")].find(
                    (b) => (b.textContent || "").includes("SF Assembly 1")
                );
                if (!asmTab) throw new Error("assembly tab missing");
                asmTab.click();
                await waitFor(() => document.querySelector(
                    ".o_sf_wo_grid .o_sf_card, .o_sf_grid .o_sf_wo_card, .o_sf_btn_start"
                ));
                const optBtn = document.querySelector(".o_sf_card_footer button[title='Options']");
                if (!optBtn) throw new Error("options button missing");
                optBtn.click();
                await waitFor(() => document.querySelector(".o_sf_options_grid"));
                const openMo = [...document.querySelectorAll(".o_sf_option_tile")].find(
                    (b) => (b.textContent || "").includes("Open Manufacturing Order")
                );
                if (!openMo) throw new Error("Open Manufacturing Order tile missing");
                openMo.click();
                await waitFor(() => !document.querySelector(".o_sf_modal"));
                await waitFor(() => document.querySelector(".o_form_view .o_form_sheet"));
                console.log("test successful");
            })().catch((e) => { console.error(e); throw e; });
            """,
            login="admin",
            timeout=120,
        )

    def test_a17_quality_step_record_search_dropdown_and_demo_sheet_link(self):
        """A17: check record getters, search dropdown anchor and demo-sheet link visibility."""
        self._setup_ui_data()
        # Settings flag reflects routings + demo data (backend check).
        cfg = self.env["res.config.settings"].create({"group_mrp_routings": True})
        demo_modules = self.env["ir.module.module"].sudo().search_count(
            [("demo", "=", True), ("state", "=", "installed")]
        )
        self.assertEqual(cfg.show_shopfloor_demo_sheet, bool(demo_modules))

        self.browser_js(
            "/odoo/shop-floor",
            """
            (async () => {
                const waitFor = async (pred, ms = 20000) => {
                    const end = Date.now() + ms;
                    while (Date.now() < end) {
                        try { if (pred()) return; } catch (e) {}
                        await new Promise((r) => setTimeout(r, 100));
                    }
                    throw new Error("timeout");
                };
                await waitFor(() => document.querySelector(".o_sf_root"));
                const onboardBtn = document.querySelector(".o_sf_onboarding_cta_bar button");
                if (onboardBtn) {
                    onboardBtn.click();
                    await waitFor(() => document.querySelector(".o_sf_wc_tile"));
                    document.querySelectorAll(".o_sf_wc_tile").forEach((t) => {
                        if (t.textContent.includes("SF ")) t.click();
                    });
                    document.querySelector(".o_sf_modal_footer .o_sf_btn_primary").click();
                    await waitFor(() => !document.querySelector(".o_sf_modal"));
                }
                await waitFor(() => document.querySelector(".o_sf_grid .o_sf_card"));
                // Open the search dropdown from the search box.
                document.querySelector(".o_sf_search_box").click();
                await waitFor(() => document.querySelector(".o_sf_search_dropdown"));
                const wrapRect = document
                    .querySelector(".o_sf_search_wrap")
                    .getBoundingClientRect();
                const ddRect = document
                    .querySelector(".o_sf_search_dropdown")
                    .getBoundingClientRect();
                if (Math.abs(ddRect.right - wrapRect.right) > 6) {
                    throw new Error(
                        "search dropdown not anchored under its toggle: " +
                            JSON.stringify({ddRect, wrapRect})
                    );
                }
                console.log("test successful");
            })().catch((e) => { console.error(e); throw e; });
            """,
            login="admin",
            timeout=120,
        )
        # Mobile: the WO filters container takes the full row.
        old_size = self.browser_size
        self.browser_size = "390x844"
        try:
            self.browser_js(
                "/odoo/shop-floor",
                """
                (async () => {
                    const waitFor = async (pred, ms = 20000) => {
                        const end = Date.now() + ms;
                        while (Date.now() < end) {
                            try { if (pred()) return; } catch (e) {}
                            await new Promise((r) => setTimeout(r, 100));
                        }
                        throw new Error("timeout");
                    };
                    await waitFor(() => document.querySelector(".o_sf_root"));
                    const onboardBtn = document.querySelector(".o_sf_onboarding_cta_bar button");
                    if (onboardBtn) {
                        onboardBtn.click();
                        await waitFor(() => document.querySelector(".o_sf_wc_tile"));
                        document.querySelectorAll(".o_sf_wc_tile").forEach((t) => {
                            if (t.textContent.includes("SF ")) t.click();
                        });
                        document.querySelector(".o_sf_modal_footer .o_sf_btn_primary").click();
                        await waitFor(() => !document.querySelector(".o_sf_modal"));
                    }
                    await waitFor(() =>
                        document.querySelector(".o_sf_mobile_header .o_sf_search_box")
                    );
                    document.querySelector(".o_sf_mobile_header .o_sf_search_box").click();
                    await waitFor(() =>
                        document.querySelector(".o_sf_mobile_header .o_sf_search_dropdown")
                    );
                    const dd = document.querySelector(
                        ".o_sf_mobile_header .o_sf_search_dropdown"
                    );
                    const woFilters = dd.querySelector(".o_sf_wo_filters");
                    if (!woFilters) throw new Error("WO filters container missing");
                    const ddRect = dd.getBoundingClientRect();
                    const woRect = woFilters.getBoundingClientRect();
                    if (Math.abs(woRect.width - (ddRect.width - 24)) > 8) {
                        throw new Error(
                            "WO filters should take the full row on small screens: " +
                                JSON.stringify({ddRect, woRect})
                        );
                    }
                    console.log("test successful");
                })().catch((e) => { console.error(e); throw e; });
                """,
                login="admin",
                timeout=120,
            )
        finally:
            self.browser_size = old_size
