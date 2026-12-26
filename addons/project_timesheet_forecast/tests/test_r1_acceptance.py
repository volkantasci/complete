# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date, datetime, timedelta

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestProjectTimesheetForecastR1Acceptance(TransactionCase):
    """Wave R1 A4: a planning manager without HR rights opens the shift Recorded action."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.analytic_plan = cls.env["account.analytic.plan"].create(
            {"name": "R1 PTF Plan"}
        )
        cls.account = cls.env["account.analytic.account"].create(
            {
                "name": "R1 PTF Account",
                "plan_id": cls.analytic_plan.id,
                "company_id": cls.company.id,
            }
        )
        cls.project = cls.env["project.project"].create(
            {"name": "R1 PTF Project", "account_id": cls.account.id}
        )
        cls.task = cls.env["project.task"].create(
            {"name": "R1 PTF Task", "project_id": cls.project.id}
        )
        cls.subtask = cls.env["project.task"].create(
            {
                "name": "R1 PTF Subtask",
                "project_id": cls.project.id,
                "parent_id": cls.task.id,
            }
        )
        assignee_user = cls.env["res.users"].create(
            {
                "name": "R1 PTF Marcus",
                "login": "r1_ptf_marcus",
                "email": "r1_ptf_marcus@example.com",
                "group_ids": [(6, 0, [cls.env.ref("base.group_user").id])],
            }
        )
        cls.employee = cls.env["hr.employee"].create(
            {"name": "R1 PTF Marcus", "user_id": assignee_user.id}
        )
        cls.manager = cls.env["res.users"].create(
            {
                "name": "R1 Planning Manager",
                "login": "r1_planning_manager",
                "email": "r1_planning_manager@example.com",
                "group_ids": [(6, 0, [
                    cls.env.ref("base.group_user").id,
                    cls.env.ref("planning.group_planning_manager").id,
                ])],
            }
        )
        cls.monday = date.today() - timedelta(days=date.today().weekday())

    def _shift(self, employees=True):
        start = datetime(
            self.monday.year, self.monday.month, self.monday.day, 0, 0, 0
        )
        wednesday = self.monday + timedelta(days=2)
        end = datetime(wednesday.year, wednesday.month, wednesday.day, 23, 59, 0)
        vals = {
            "project_id": self.project.id,
            "task_id": self.task.id,
            "start_datetime": start,
            "end_datetime": end,
            "allocated_hours": 24.0,
            "state": "2_published",
        }
        if employees:
            vals["resource_ids"] = [(6, 0, [self.employee.resource_id.id])]
        return self.env["planning.slot"].create(vals)

    def test_a4_recorded_action_uses_public_employees_without_hr_rights(self):
        self.assertFalse(self.manager.has_group('hr.group_hr_user'))
        shift = self._shift()
        self.assertEqual(shift.employee_ids.ids, shift.employee_public_ids.ids)
        self.assertIn(self.employee.id, shift.employee_public_ids.ids)

        action = shift.with_user(self.manager).action_open_timesheets()
        admin_action = shift.action_open_timesheets()
        self.assertEqual(action["res_model"], "account.analytic.line")
        self.assertEqual(action["name"], admin_action["name"])
        self.assertEqual(action["view_mode"], admin_action["view_mode"])
        self.assertEqual(action['domain'], admin_action['domain'])

        # The domain filters timesheets by the shift employees, project, task + subtasks
        # and the shift date window.
        leaves = action['domain']
        self.assertIn(("employee_id", "in", [self.employee.id]), leaves)
        self.assertIn(("project_id", "=", self.project.id), leaves)
        self.assertIn(("task_id", "=", self.task.id), leaves)
        self.assertIn(("task_id", "child_of", self.task.id), leaves)
        self.assertIn(("date", ">=", self.monday), leaves)
        self.assertIn(("date", "<=", self.monday + timedelta(days=2)), leaves)

        context = action.get('context') or {}
        self.assertEqual(context.get('default_employee_id'), self.employee.id)
        self.assertEqual(context.get('default_project_id'), self.project.id)
        self.assertEqual(context.get('default_task_id'), self.task.id)
        self.assertTrue(context.get('default_date'))
        self.assertEqual(
            context.get('default_employee_id'),
            admin_action['context'].get('default_employee_id'),
        )

        # A shift without employees leaves the default employee empty.
        empty_shift = self._shift(employees=False)
        empty_action = empty_shift.with_user(self.manager).action_open_timesheets()
        self.assertEqual(
            (empty_action.get('context') or {}).get('default_employee_id'),
            (empty_shift.action_open_timesheets().get('context') or {}).get('default_employee_id'),
        )
        self.assertFalse((empty_action.get('context') or {}).get('default_employee_id'))
