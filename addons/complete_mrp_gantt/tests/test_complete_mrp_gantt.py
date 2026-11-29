# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, timedelta

from odoo import Command
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestCompleteMrpGantt(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.workcenter = cls.env["mrp.workcenter"].create({"name": "CNC Line 1"})
        cls.product = cls.env["product.product"].create(
            {"name": "Machined Housing", "is_storable": True}
        )
        cls.component = cls.env["product.product"].create(
            {"name": "Aluminum Billet", "is_storable": True}
        )
        cls.bom = cls.env["mrp.bom"].create(
            {
                "product_tmpl_id": cls.product.product_tmpl_id.id,
                "product_qty": 1.0,
                "bom_line_ids": [
                    Command.create({"product_id": cls.component.id, "product_qty": 1.0}),
                ],
                "operation_ids": [
                    Command.create(
                        {
                            "name": "Rough Milling",
                            "workcenter_id": cls.workcenter.id,
                            "time_cycle_manual": 60.0,
                        }
                    ),
                    Command.create(
                        {
                            "name": "Surface Finish",
                            "workcenter_id": cls.workcenter.id,
                            "time_cycle_manual": 30.0,
                        }
                    ),
                ],
            }
        )

    def _make_production(self, start_dt):
        production = self.env["mrp.production"].create(
            {
                "product_id": self.product.id,
                "product_qty": 1.0,
                "bom_id": self.bom.id,
                "date_start": start_dt,
                "date_finished": start_dt + timedelta(hours=2),
            }
        )
        production.action_confirm()
        return production

    def test_gantt_views_wired_into_mrp_actions(self):
        for xmlid in (
            "mrp.action_mrp_workorder_workcenter",
            "mrp.action_mrp_workorder_production",
            "mrp.mrp_workorder_todo",
            "mrp.mrp_production_action",
        ):
            action = self.env.ref(xmlid)
            self.assertIn("gantt", action.view_mode.split(","))
        wo_view = self.env["mrp.workorder"].get_view(view_type="gantt")
        self.assertIn("blocked_by_workorder_ids", wo_view["arch"])
        mo_view = self.env["mrp.production"].get_view(view_type="gantt")
        self.assertIn("date_finished", mo_view["arch"])

    def test_overlap_detection_and_predecessor_alignment(self):
        base = datetime(2026, 6, 1, 8, 0, 0)
        mo = self._make_production(base)
        wo1, wo2 = mo.workorder_ids[:2]
        # wo1 duration_expected=60m -> 08:00..09:00; wo2 duration_expected=30m -> 08:30..09:00
        wo1.write({"date_start": base, "date_finished": base + timedelta(hours=1)})
        wo2.write(
            {
                "date_start": base + timedelta(minutes=30),
                "date_finished": base + timedelta(hours=1),
                "blocked_by_workorder_ids": [Command.link(wo1.id)],
            }
        )
        wo1.invalidate_recordset(["gantt_overlap_count"])
        wo2.invalidate_recordset(["gantt_overlap_count"])
        self.assertEqual(wo1.gantt_overlap_count, 1)
        self.assertEqual(wo2.gantt_overlap_count, 1)

        wo2.action_align_after_predecessors()
        self.assertEqual(wo2.date_start, base + timedelta(hours=1))
        self.assertEqual(wo2.date_finished, base + timedelta(minutes=90))
        wo1.invalidate_recordset(["gantt_overlap_count"])
        self.assertEqual(wo1.gantt_overlap_count, 0)

    def test_shift_window_cascades_and_shifts_production(self):
        base = datetime(2026, 6, 2, 9, 0, 0)
        mo = self._make_production(base)
        wo1, wo2 = mo.workorder_ids[:2]
        wo1.write({"date_start": base, "date_finished": base + timedelta(hours=1)})
        wo2.write(
            {
                "date_start": base + timedelta(hours=1),
                "date_finished": base + timedelta(minutes=90),
                "blocked_by_workorder_ids": [Command.link(wo1.id)],
            }
        )
        wo1.action_shift_window(delta_hours=2.0)
        self.assertEqual(wo1.date_start, base + timedelta(hours=2))
        self.assertEqual(wo1.date_finished, base + timedelta(hours=3))
        self.assertEqual(wo2.date_start, base + timedelta(hours=3))
        self.assertEqual(wo2.date_finished, base + timedelta(hours=3, minutes=30))

        mo.action_shift_production_window(delta_hours=24.0)
        self.assertEqual(mo.date_start, base + timedelta(hours=26))
        self.assertEqual(wo1.date_start, base + timedelta(hours=26))
