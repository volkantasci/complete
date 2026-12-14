# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date, datetime, timedelta

from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged
from odoo.tools import mute_logger
from psycopg2 import IntegrityError


@tagged("post_install", "-at_install")
class TestProjectForecast(TransactionCase):
    """Project Planning: shift linking, templates, totals, privacy & uninstall."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.project = cls.env["project.project"].create({"name": "Project Alpha"})
        cls.other_project = cls.env["project.project"].create({"name": "Project Omega"})
        cls.user_emp = cls.env["res.users"].create(
            {
                "name": "Forecast Assignee",
                "login": "forecast_assignee_test",
                "email": "forecast.assignee@example.com",
                "group_ids": [(6, 0, [cls.env.ref("base.group_user").id])],
            }
        )
        cls.employee = cls.env["hr.employee"].create(
            {
                "name": "Forecast Assignee",
                "user_id": cls.user_emp.id,
            }
        )
        cls.task = cls.env["project.task"].create(
            {
                "name": "Task One",
                "project_id": cls.project.id,
                "user_ids": [(4, cls.user_emp.id)],
            }
        )
        cls.subtask = cls.env["project.task"].create(
            {
                "name": "Subtask One",
                "project_id": cls.project.id,
                "parent_id": cls.task.id,
            }
        )
        cls.template = cls.env["planning.slot.template"].create(
            {
                "start_time": 8.0,
                "end_time": 17.0,
                "duration_days": 1,
                "project_id": cls.project.id,
                "task_id": cls.task.id,
            }
        )

    def _next_weekday(self, weekday, hour=8):
        """Datetime for the next occurrence of ``weekday`` (0=Mon), always future."""
        today = date.today()
        days_ahead = (weekday - today.weekday()) % 7 or 7
        day = today + timedelta(days=days_ahead)
        return datetime(day.year, day.month, day.day, hour, 0, 0)

    # ------------------------------------------------------------------
    # A10: shift linking, private-task guard & company consistency
    # ------------------------------------------------------------------
    def test_10_shift_links_task_project_and_guards(self):
        start = self._next_weekday(0)
        end = start + timedelta(hours=8)
        slot = self.env["planning.slot"].create(
            {
                "task_id": self.task.id,
                "start_datetime": start,
                "end_datetime": end,
            }
        )
        # R8: the project syncs from the task and resources default to the
        # assignee's employee resource while the shift is still empty.
        self.assertEqual(slot.project_id, self.project)
        self.assertEqual(slot.resource_ids, self.employee.resource_id)

        # R8: a task without its project is blocked by the DB check constraint.
        with mute_logger("odoo.sql_db"), self.assertRaises(IntegrityError):
            self.env["planning.slot"].create(
                {
                    "task_id": self.task.id,
                    "project_id": False,
                    "start_datetime": start,
                    "end_datetime": end,
                }
            )

        # R9: changing a project's company while its shifts live in another
        # company is rejected with a user error.
        company_b = self.env["res.company"].create({"name": "Beta Company"})
        project_gamma = self.env["project.project"].create({"name": "Project Gamma"})
        self.env["planning.slot"].create(
            {
                "project_id": project_gamma.id,
                "start_datetime": start,
                "end_datetime": end,
            }
        )
        with self.assertRaises(UserError):
            project_gamma.write({"company_id": company_b.id})

        # R8: moving the project away from the task's project drops the task.
        slot.write({"project_id": self.other_project.id})
        self.assertFalse(slot.task_id)

    # ------------------------------------------------------------------
    # A11: template defaults & publication dirty tracking
    # ------------------------------------------------------------------
    def test_11_template_defaults_and_publication_flag(self):
        start = self._next_weekday(0)
        end = start + timedelta(hours=9)
        slot = self.env["planning.slot"].create(
            {
                "template_id": self.template.id,
                "start_datetime": start,
                "end_datetime": end,
            }
        )
        # Applying the template populates its project and task automatically.
        self.assertEqual(slot.project_id, self.project)
        self.assertEqual(slot.task_id, self.task)

        # R10: relocating a published shift flags it as modified since publication.
        slot.write({"state": "2_published"})
        self.assertFalse(slot.publication_warning)
        task_beta = self.env["project.task"].create(
            {
                "name": "Task Beta",
                "project_id": self.other_project.id,
            }
        )
        slot.write({"task_id": task_beta.id})
        self.assertTrue(slot.publication_warning)
        self.assertEqual(slot.project_id, self.other_project)

    # ------------------------------------------------------------------
    # A12: project forecast totals & task scheduled date
    # ------------------------------------------------------------------
    def test_12_project_total_forecast_time(self):
        # Open shifts keep their raw span as allocated hours, so two dated
        # shifts of 16.0h + 16.5h round up to 33 planned hours.
        monday = self._next_weekday(0)
        project_id = self.project.id
        self.env["planning.slot"].create(
            {
                "project_id": project_id,
                "start_datetime": monday,
                "end_datetime": monday + timedelta(hours=16),
            }
        )
        self.env["planning.slot"].create(
            {
                "project_id": project_id,
                "start_datetime": monday,
                "end_datetime": monday + timedelta(hours=16, minutes=30),
            }
        )
        self.assertEqual(self.project.total_forecast_time, 33)

    def test_12_task_scheduled_datetime(self):
        monday = self._next_weekday(0)
        tuesday = monday + timedelta(days=1)
        self.env["planning.slot"].create(
            {
                "task_id": self.task.id,
                "start_datetime": tuesday,
                "end_datetime": tuesday + timedelta(hours=9),
            }
        )
        self.env["planning.slot"].create(
            {
                "task_id": self.subtask.id,
                "start_datetime": monday,
                "end_datetime": monday + timedelta(hours=9),
            }
        )
        # The earliest upcoming shift across task and sub-tasks wins: Monday.
        self.assertEqual(self.task.scheduled_datetime, monday)

    # ------------------------------------------------------------------
    # A19: private-project shift template visibility
    # ------------------------------------------------------------------
    def test_19_private_project_template_visibility(self):
        group_user = self.env.ref("base.group_user")
        group_pm = self.env.ref("project.group_project_manager")
        manager = self.env["res.users"].create(
            {
                "name": "Forecast PM",
                "login": "forecast_pm_test",
                "email": "forecast.pm@example.com",
                "group_ids": [(6, 0, [group_user.id, group_pm.id])],
            }
        )
        member = self.env["res.users"].create(
            {
                "name": "Forecast Member",
                "login": "forecast_member_test",
                "email": "forecast.member@example.com",
                "group_ids": [(6, 0, [group_user.id])],
            }
        )
        outsider = self.env["res.users"].create(
            {
                "name": "Forecast Outsider",
                "login": "forecast_outsider_test",
                "email": "forecast.outsider@example.com",
                "group_ids": [(6, 0, [group_user.id])],
            }
        )
        private_project = self.env["project.project"].create(
            {
                "name": "Private Alpha",
                "privacy_visibility": "invited_users",
                "user_id": manager.id,
                "allowed_internal_user_ids": [(6, 0, [manager.id, member.id])],
            }
        )
        private_tpl = self.env["planning.slot.template"].create(
            {
                "start_time": 9.0,
                "end_time": 12.0,
                "duration_days": 1,
                "project_id": private_project.id,
            }
        )
        # Project managers read every template, private ones included.
        self.assertIn(
            private_tpl,
            self.env(user=manager.id)["planning.slot.template"].search([]),
        )
        # Explicitly allowed internal users see it as well.
        self.assertIn(
            private_tpl,
            self.env(user=member.id)["planning.slot.template"].search([]),
        )
        # Anyone else cannot see templates of private projects.
        self.assertNotIn(
            private_tpl,
            self.env(user=outsider.id)["planning.slot.template"].search([]),
        )

    # ------------------------------------------------------------------
    # View compilation of every inherited view
    # ------------------------------------------------------------------
    def test_views_compile(self):
        expectations = [
            ("planning.complete_planning_slot_form", "form", "planning.slot", "project_id"),
            ("planning.complete_planning_slot_list", "list", "planning.slot", "task_id"),
            ("planning.complete_planning_slot_gantt", "gantt", "planning.slot", "forecast_gantt"),
            (
                "planning.complete_planning_slot_calendar",
                "calendar",
                "planning.slot",
                "project_id",
            ),
            (
                "planning.complete_planning_slot_kanban",
                "kanban",
                "planning.slot",
                "project_id",
            ),
            (
                "planning.complete_planning_slot_search",
                "search",
                "planning.slot",
                "group_by_project",
            ),
            (
                "planning.complete_planning_tpl_form",
                "form",
                "planning.slot.template",
                "project_id",
            ),
            (
                "planning.complete_planning_tpl_list",
                "list",
                "planning.slot.template",
                "project_id",
            ),
            (
                "planning.complete_planning_tpl_search",
                "search",
                "planning.slot.template",
                "my_projects",
            ),
            (
                "planning.complete_planning_analysis_search",
                "search",
                "planning.analysis.report",
                "group_project",
            ),
            ("project.edit_project", "form", "project.project", "total_forecast_time"),
            ("project.view_task_form2", "form", "project.task", "scheduled_datetime"),
        ]
        for xid, view_type, model_name, needle in expectations:
            with self.subTest(view=xid):
                view = self.env.ref(xid)
                loaded = self.env[model_name].get_view(view_id=view.id, view_type=view_type)
                self.assertIn(needle, loaded["arch"])

    # ------------------------------------------------------------------
    # A20: uninstall hook restoration
    # ------------------------------------------------------------------
    def test_uninstall_hook_restores_planning_entries(self):
        from odoo.addons.project_forecast import _uninstall_hook

        menu = self.env.ref("planning.planning_menu_schedule_by_resource")
        forecast_action = self.env.ref(
            "project_forecast.project_forecast_action_schedule_by_employee"
        )
        base_action = self.env.ref("planning.planning_action_schedule_by_resource")
        # Installed state: the menu points at the project-aware action and the
        # permissive shipped template rule is deactivated.
        self.assertEqual(menu.action, forecast_action)
        base_rule = self.env.ref("planning.access_planning_slot_template_user")
        self.assertFalse(base_rule.active)

        _uninstall_hook(self.env)

        self.assertEqual(menu.action, base_action)
        self.assertTrue(base_rule.active)

    def test_actions_and_menus_wiring(self):
        by_project = self.env.ref("project_forecast.planning_action_schedule_by_project")
        self.assertEqual(by_project.path, "schedule-by-project")
        menu = self.env.ref("project_forecast.planning_menu_schedule_by_project")
        self.assertEqual(menu.sequence, 30)
        self.assertEqual(menu.parent_id, self.env.ref("planning.planning_menu_schedule"))
        embedded = self.env.ref("project_forecast.project_embedded_action_planning")
        self.assertEqual(
            embedded.parent_action_id,
            self.env.ref("project.act_project_project_2_project_task_all"),
        )
        self.assertIn(
            self.env.ref("planning.group_planning_user"), embedded.groups_ids
        )