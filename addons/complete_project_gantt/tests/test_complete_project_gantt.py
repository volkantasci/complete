# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Tests for complete_project_gantt timeline scheduling, shifting, and Gantt data API."""

from __future__ import annotations

from datetime import datetime

from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestCompleteProjectGantt(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.rollout_project = cls.env["project.project"].create(
            {"name": "ERP Rollout", "allow_task_dependencies": True}
        )

    def _make_task(self, title: str, **extra):
        payload = {"name": title, "project_id": self.rollout_project.id, **extra}
        return self.env["project.task"].create(payload)

    def test_01_date_constraint_and_deadline_scheduling(self):
        with self.assertRaises(ValidationError):
            self._make_task(
                "Invalid Range Task",
                gantt_date_start=datetime(2026, 12, 10, 12, 0),
                date_deadline=datetime(2026, 12, 9, 12, 0),
            )

        task = self._make_task(
            "Backfill Start Date",
            allocated_hours=16.0,
            date_deadline=datetime(2026, 12, 12, 18, 0),
        )
        updated = task.action_schedule_from_deadline()
        self.assertEqual(updated, task)
        self.assertEqual(task.gantt_date_start, datetime(2026, 12, 12, 2, 0))

        # Shift both timestamps forward by 3 days
        task.action_shift_schedule(3)
        self.assertEqual(task.gantt_date_start, datetime(2026, 12, 15, 2, 0))
        self.assertEqual(task.date_deadline, datetime(2026, 12, 15, 18, 0))

    def test_02_gantt_data_dependencies_and_task_actions(self):
        t1 = self._make_task(
            "Design Architecture",
            gantt_date_start=datetime(2026, 12, 1, 9, 0),
            date_deadline=datetime(2026, 12, 3, 18, 0),
        )
        t2 = self._make_task(
            "Implement Modules",
            gantt_date_start=datetime(2026, 12, 4, 9, 0),
            date_deadline=datetime(2026, 12, 6, 18, 0),
            depend_on_ids=[(4, t1.id)],
        )
        data = self.env["project.task"].get_gantt_data(
            domain=[("project_id", "=", self.rollout_project.id)],
            groupby=["project_id"],
            read_specification={"name": {}, "gantt_date_start": {}, "date_deadline": {}},
        )
        record_ids = {rec["id"] for rec in data["records"]}
        self.assertTrue({t1.id, t2.id}.issubset(record_ids))
        self.assertIn(t1, t2.depend_on_ids)
        self.assertIn(t2, t1.dependent_ids)

        for xmlid in (
            "project.act_project_project_2_project_task_all",
            "project.action_view_my_task",
            "project.action_view_all_task",
        ):
            action = self.env.ref(xmlid)
            self.assertIn("gantt", action.view_mode.split(","))
