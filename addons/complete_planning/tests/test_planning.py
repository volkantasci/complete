# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Tests for complete_planning roles, shifts, conflicts, publishing, claiming, and week copy."""

from __future__ import annotations

from datetime import date, datetime

from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestCompletePlanning(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.support_role = cls.env["complete.planning.role"].create(
            {"name": "Teknik Destek", "color": 4}
        )
        user_groups = [
            cls.env.ref("base.group_user").id,
            cls.env.ref("complete_planning.group_planning_user").id,
        ]
        cls.emp_user = cls.env["res.users"].create(
            {
                "name": "Kerem Demir",
                "login": "kerem.planning@example.com",
                "email": "kerem.planning@example.com",
                "group_ids": [(6, 0, user_groups)],
            }
        )
        cls.worker = cls.env["hr.employee"].create(
            {
                "name": "Kerem Demir",
                "user_id": cls.emp_user.id,
                "company_id": cls.env.company.id,
            }
        )

    def _make_shift(self, start: datetime, end: datetime, **extra):
        vals = {
            "role_id": self.support_role.id,
            "shift_start": start,
            "shift_end": end,
            **extra,
        }
        return self.env["complete.planning.slot"].create(vals)

    def test_01_planned_hours_and_overlap_detection(self):
        s1 = self._make_shift(
            datetime(2026, 12, 7, 9, 0),
            datetime(2026, 12, 7, 17, 0),
            employee_id=self.worker.id,
            load_percent=50.0,
        )
        self.assertAlmostEqual(s1.planned_hours, 4.0, places=2)
        self.assertEqual(s1.conflict_count, 0)

        s2 = self._make_shift(
            datetime(2026, 12, 7, 13, 0),
            datetime(2026, 12, 7, 18, 0),
            employee_id=self.worker.id,
        )
        s1.invalidate_recordset(["conflict_count"])
        self.assertEqual(s1.conflict_count, 1)
        self.assertEqual(s2.conflict_count, 1)

        with self.assertRaises(ValidationError):
            self._make_shift(datetime(2026, 12, 7, 18, 0), datetime(2026, 12, 7, 9, 0))

    def test_02_publish_and_claim_open_shift(self):
        open_slot = self._make_shift(
            datetime(2026, 12, 8, 9, 0),
            datetime(2026, 12, 8, 17, 0),
        )
        self.assertEqual(open_slot.state, "draft")
        open_slot.action_publish()
        self.assertEqual(open_slot.state, "published")

        open_slot.with_user(self.emp_user).action_claim_open_shift()
        self.assertEqual(open_slot.employee_id, self.worker)

        with self.assertRaises(UserError):
            open_slot.with_user(self.emp_user).action_claim_open_shift()

    def test_03_copy_previous_week_and_gantt_data(self):
        self._make_shift(
            datetime(2026, 12, 1, 9, 0),
            datetime(2026, 12, 1, 17, 0),
            employee_id=self.worker.id,
            state="published",
        )
        copied = self.env["complete.planning.slot"].action_copy_previous_week(
            target_week_start=date(2026, 12, 7)
        )
        self.assertEqual(len(copied), 1)
        self.assertEqual(copied.state, "draft")
        self.assertEqual(copied.shift_start, datetime(2026, 12, 8, 9, 0))

        copied_again = self.env["complete.planning.slot"].action_copy_previous_week(
            target_week_start=date(2026, 12, 7)
        )
        self.assertEqual(len(copied_again), 0)

        gantt_data = self.env["complete.planning.slot"].get_gantt_data(
            domain=[("employee_id", "=", self.worker.id)],
            groupby=["employee_id"],
            read_specification={"name": {}, "shift_start": {}, "shift_end": {}},
        )
        self.assertGreaterEqual(len(gantt_data["records"]), 2)
