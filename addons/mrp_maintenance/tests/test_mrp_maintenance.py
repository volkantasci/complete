# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, timedelta

from odoo.addons.mrp_maintenance import uninstall_hook
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged

EXPECTED_BRIDGES = (
    "maintenance_enterprise",
    "mrp_maintenance",
    "mrp_subcontracting_quality",
    "mrp_workorder_plm",
    "purchase_mrp_workorder_quality",
    "purchase_quality_control",
    "quality_mrp",
    "quality_mrp_workorder",
    "quality_mrp_workorder_worksheet",
    "quality_repair",
    "stock_fleet_enterprise",
)

DEFERRED_OR_EXCLUDED = (
    "stock_barcode_fleet",
    "stock_barcode_mrp",
    "stock_barcode_mrp_subcontracting",
    "stock_barcode_product_expiry",
    "stock_barcode_quality_control",
    "stock_barcode_quality_mrp",
)


@tagged("post_install", "-at_install")
class TestMrpMaintenanceBridge(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.team_a = cls.env["maintenance.team"].create({"name": "WC Team A"})
        cls.team_b = cls.env["maintenance.team"].create({"name": "WC Team B"})
        cls.wc_a = cls.env["mrp.workcenter"].create(
            {
                "name": "CNC Mill Alpha",
                "code": "CNCA",
                "maintenance_team_id": cls.team_a.id,
            }
        )
        cls.wc_b = cls.env["mrp.workcenter"].create(
            {
                "name": "CNC Mill Beta",
                "code": "CNCB",
                "maintenance_team_id": cls.team_b.id,
            }
        )
        cls.eq_a = cls.env["maintenance.equipment"].create(
            {
                "name": "Spindle Alpha",
                "workcenter_id": cls.wc_a.id,
                "maintenance_team_id": cls.team_a.id,
            }
        )
        cls.eq_b = cls.env["maintenance.equipment"].create(
            {
                "name": "Spindle Beta",
                "workcenter_id": cls.wc_b.id,
                "maintenance_team_id": cls.team_b.id,
            }
        )
        cls.stage_open = cls.env["maintenance.stage"].create(
            {"name": "Scheduled WC", "create_leaves": True}
        )
        cls.stage_draft = cls.env["maintenance.stage"].create(
            {"name": "Unconfirmed WC", "create_leaves": False}
        )
        cls.product = cls.env["product.product"].create(
            {"name": "Machined Bracket", "is_storable": True}
        )

    def test_a1_auto_install_and_deferred_absence(self):
        mods = self.env["ir.module.module"].sudo().search([("name", "in", EXPECTED_BRIDGES)])
        installed = {m.name: m for m in mods if m.state == "installed"}
        self.assertEqual(set(installed), set(EXPECTED_BRIDGES))
        for name, mod in installed.items():
            self.assertFalse(mod.application, f"{name} must not be marked application=True")

        deferred = (
            self.env["ir.module.module"]
            .sudo()
            .search([("name", "in", DEFERRED_OR_EXCLUDED), ("state", "=", "installed")])
        )
        self.assertFalse(
            deferred, f"Unexpected deferred modules installed: {deferred.mapped('name')}"
        )

    def test_a2_cross_row_equipment_gantt_drag_blocked(self):
        req = self.env["maintenance.request"].create(
            {
                "name": "Belt check",
                "maintenance_for": "equipment",
                "equipment_id": self.eq_a.id,
                "maintenance_team_id": self.team_a.id,
                "schedule_date": datetime(2027, 1, 11, 9, 0),
                "schedule_end": datetime(2027, 1, 11, 10, 0),
            }
        )
        with self.assertRaises(UserError):
            req.with_context(gantt_reschedule=True).write({"equipment_id": self.eq_b.id})
        req.write({"equipment_id": self.eq_b.id})
        self.assertEqual(req.equipment_id, self.eq_b)

    def test_a3_blocking_leaves_overlap_autoshift_and_unavailability(self):
        start = datetime(2027, 1, 18, 9, 0)
        stop = datetime(2027, 1, 18, 11, 0)
        req1 = self.env["maintenance.request"].create(
            {
                "name": "Quarterly calibration",
                "maintenance_for": "workcenter",
                "workcenter_id": self.wc_a.id,
                "maintenance_team_id": self.team_a.id,
                "stage_id": self.stage_open.id,
                "block_workcenter": True,
                "schedule_date": start,
                "schedule_end": stop,
                "maintenance_type": "preventive",
            }
        )
        leaves_model = self.env["resource.calendar.leaves"]
        leaves = leaves_model.search([("resource_id", "=", self.wc_a.resource_id.id)])
        self.assertTrue(leaves, "Blocking work-center request must create resource calendar leave")

        # Manual overlap raises UserError
        with self.assertRaises(UserError):
            self.env["maintenance.request"].create(
                {
                    "name": "Conflicting overhaul",
                    "maintenance_for": "workcenter",
                    "workcenter_id": self.wc_a.id,
                    "maintenance_team_id": self.team_a.id,
                    "stage_id": self.stage_open.id,
                    "block_workcenter": True,
                    "schedule_date": start + timedelta(minutes=30),
                    "schedule_end": stop + timedelta(minutes=30),
                }
            )

        # Recurring copy shifts forward automatically instead of failing
        shifted = req1.copy(
            {"schedule_date": start, "schedule_end": stop, "stage_id": self.stage_open.id}
        )
        self.assertGreaterEqual(shifted.schedule_date, stop)

        # Stage toggle drops and restores blocking leaves
        self.stage_open.create_leaves = False
        self.assertFalse(leaves_model.search([("resource_id", "=", self.wc_a.resource_id.id)]))
        self.stage_open.create_leaves = True
        self.assertTrue(leaves_model.search([("resource_id", "=", self.wc_a.resource_id.id)]))

        # Work-center Gantt unavailability reflects maintenance leaf
        unavail = self.env["mrp.workcenter"]._get_gantt_unavailability(
            [self.wc_a.id], start - timedelta(hours=2), stop + timedelta(hours=2), "mrp.workorder"
        )
        self.assertTrue(unavail.get(self.wc_a.id))

        # Request cancel clears its leaves
        req1.cancel_equipment_request()
        shifted.unlink()
        self.assertFalse(leaves_model.search([("resource_id", "=", self.wc_a.resource_id.id)]))

    def test_a3_autoshift_700_day_cap_warning_activity(self):
        anchor = datetime(2027, 2, 1, 8, 0)
        self.env["resource.calendar.leaves"].create(
            {
                "name": "Long shutdown",
                "resource_id": self.wc_b.resource_id.id,
                "calendar_id": self.wc_b.resource_calendar_id.id,
                "date_from": anchor - timedelta(days=1),
                "date_to": anchor + timedelta(days=720),
            }
        )
        base_req = self.env["maintenance.request"].create(
            {
                "name": "Annual lube",
                "maintenance_for": "workcenter",
                "workcenter_id": self.wc_b.id,
                "maintenance_team_id": self.team_b.id,
                "stage_id": self.stage_draft.id,
                "block_workcenter": True,
                "schedule_date": anchor,
                "schedule_end": anchor + timedelta(hours=1),
                "maintenance_type": "preventive",
            }
        )
        nxt = base_req.with_context(mrp_maintenance_auto_shift=True).copy(
            {
                "stage_id": self.stage_open.id,
                "schedule_date": anchor,
                "schedule_end": anchor + timedelta(hours=1),
            }
        )
        self.assertTrue(
            nxt.activity_ids,
            "Exceeding the 700-day slot search must log a scheduling warning activity",
        )

    def test_a4_defaults_mo_smart_button_and_uninstall_hook(self):
        eq_act = self.eq_a.button_mrp_workcenter()
        self.assertEqual(eq_act["res_id"], self.wc_a.id)

        mo = self.env["mrp.production"].create({"product_id": self.product.id, "product_qty": 2.0})
        r1 = self.env["maintenance.request"].create(
            {
                "name": "MO Maint 1",
                "production_id": mo.id,
                "maintenance_for": "workcenter",
                "workcenter_id": self.wc_a.id,
                "stage_id": self.stage_draft.id,
            }
        )
        self.assertEqual(r1.maintenance_team_id, self.team_a)
        single = mo.open_maintenance_request_mo()
        self.assertEqual(single.get("res_id"), r1.id)
        self.assertEqual(single.get("view_mode"), "form")

        self.env["maintenance.request"].create(
            {
                "name": "MO Maint 2",
                "production_id": mo.id,
                "maintenance_for": "equipment",
                "equipment_id": self.eq_b.id,
                "stage_id": self.stage_draft.id,
            }
        )
        multi = mo.open_maintenance_request_mo()
        self.assertNotIn("res_id", multi)

        uninstall_hook(self.env)
        equip_action = self.env.ref(
            "maintenance_enterprise.maintenance_request_action_view_gantt_equipment"
        )
        self.assertEqual(equip_action.domain, "[(1, '=', 1)]")
