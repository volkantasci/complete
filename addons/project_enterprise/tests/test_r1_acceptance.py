# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import os
from datetime import datetime, timedelta
from unittest import mock

import odoo
from odoo import Command, fields
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestProjectEnterpriseR1Acceptance(TransactionCase):
    """Wave R1 A1/A2: planner work-interval lookup and joined-parent deadline search."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.tz = 'UTC'
        # Company calendar: 4h workdays; the assignee's own calendar: 8h workdays.
        cls.company_calendar = cls.env['resource.calendar'].create({
            'name': 'R1 Company 20h',
            'company_id': cls.env.company.id,
            'attendance_ids': [Command.clear()] + [Command.create({
                'dayofweek': str(day), 'hour_from': 8.0, 'hour_to': 12.0,
            }) for day in range(5)],
        })
        cls.assignee_calendar = cls.env['resource.calendar'].create({
            'name': 'R1 Assignee 40h',
            'company_id': cls.env.company.id,
            'attendance_ids': [Command.clear()] + [Command.create({
                'dayofweek': str(day), 'hour_from': 9.0, 'hour_to': 17.0,
            }) for day in range(5)],
        })
        cls.env.company.resource_calendar_id = cls.company_calendar
        cls.project = cls.env['project.project'].create({
            'name': 'R1 Planner Project',
            'privacy_visibility': 'employees',
        })
        cls.assignee = cls.env['res.users'].create({
            'name': 'R1 Assignee',
            'login': 'r1_pe_assignee@example.com',
            'group_ids': [Command.set([cls.env.ref('base.group_user').id])],
        })
        cls.planner = cls.env['res.users'].create({
            'name': 'R1 Planner',
            'login': 'r1_pe_planner@example.com',
            'group_ids': [Command.set([
                cls.env.ref('base.group_user').id,
                cls.env.ref('project.group_project_user').id,
            ])],
        })
        cls.hr_installed = 'hr.employee' in cls.env
        cls.assignee_employee = False
        cls.assignee_resource = cls.env['resource.resource']
        if cls.hr_installed:
            cls.assignee_employee = cls.env['hr.employee'].create({
                'name': 'R1 Assignee Employee',
                'user_id': cls.assignee.id,
                'resource_calendar_id': cls.assignee_calendar.id,
            })
            today = fields.Date.context_today(cls.env.user)
            start = today - timedelta(days=30)
            version = cls.assignee_employee.create_contract(start)
            version.write({'resource_calendar_id': cls.assignee_calendar.id})
            cls.assignee_employee.resource_calendar_id = cls.assignee_calendar.id
        else:
            # Without the HR bridge the planner's resource hook is the company default;
            # the test binds the assignee's resource directly to mirror the HR bridge.
            cls.assignee_resource = cls.env['resource.resource'].create({
                'name': 'R1 Assignee Resource',
                'resource_type': 'user',
                'user_id': cls.assignee.id,
                'calendar_id': cls.assignee_calendar.id,
            })

    def _workday(self, offset, hour=9):
        day = fields.Date.context_today(self.env.user) + timedelta(days=offset)
        return datetime(day.year, day.month, day.day, hour, 0, 0)

    def _thursday_monday(self):
        offset = (3 - datetime.now().weekday()) % 7 or 7
        thursday = self._workday(offset, 9)
        return thursday, thursday + timedelta(days=4)

    def _task(self, name, project=None, **vals):
        return self.env['project.task'].create({
            'name': name,
            'project_id': (project or self.project).id,
            **vals,
        })

    def test_a1_planner_without_hr_rights_gets_assignee_calendar_hours(self):
        if self.hr_installed:
            self.assertFalse(self.planner.has_group('hr.group_hr_user'))
        thursday, monday = self._thursday_monday()
        task = self._task('R1 HR Loan', user_ids=[Command.link(self.assignee.id)])
        # Without HR, the employee's resource is only resolved behind the elevated lookup.
        looked_up = []
        users_model = type(self.env['res.users'])
        original = users_model._get_valid_work_intervals
        original_resource = users_model._get_project_task_resource
        def spy(users, start, end, calendars=None):
            looked_up.append((users.env.su, tuple(users.ids)))
            return original(users, start, end, calendars=calendars)
        def resource_for(users):
            if not self.hr_installed and users.id == self.assignee.id:
                return self.assignee_resource
            return original_resource(users)
        planner_task = task.with_user(self.planner)
        with mock.patch.object(users_model, '_get_project_task_resource', resource_for), \
                mock.patch.object(users_model, '_get_valid_work_intervals', spy):
            planner_task.write({
                'planned_date_begin': thursday,
                'date_deadline': monday,
            })
            planner_task.invalidate_recordset(['allocated_hours'])
            # Reading the field runs the lazy recompute inside the spy.
            self.assertGreater(planner_task.allocated_hours, 0.0)
        # Only the work-interval lookup was elevated; the task write stays the planner's.
        self.assertTrue(looked_up)
        self.assertTrue(all(flag for flag, _ids in looked_up))
        self.assertIn((self.assignee.id,), [ids for _flag, ids in looked_up])
        task.invalidate_recordset(['allocated_hours'])
        # Thu 09:00 -> Mon 09:00: Thu 8h + Fri 8h on the assignee's 40h calendar;
        # the company calendar (4h/day, 08-12) would only offer 7h.
        self.assertAlmostEqual(task.allocated_hours, 16.0, places=2)

    def test_a1_task_and_user_reads_keep_current_rights(self):
        # A planner cannot read a followers-only project task: computing its hours raises.
        private_project = self.env['project.project'].create({
            'name': 'R1 Private Project',
            'privacy_visibility': 'followers',
        })
        private_task = self._task(
            'R1 Unreadable Task', project=private_project,
            user_ids=[Command.link(self.assignee.id)],
        )
        thursday, monday = self._thursday_monday()
        with self.assertRaises(AccessError):
            private_task.with_user(self.planner).write({
                'planned_date_begin': thursday, 'date_deadline': monday,
            })
        # The work-interval helper receives the recordset in the current user's env
        # (never sudo); only the lookup it delegates to is elevated.
        task = self._task(
            'R1 Rights Check', user_ids=[Command.link(self.assignee.id)],
            planned_date_begin=thursday, date_deadline=monday,
        )
        planner_task = task.with_user(self.planner)
        helper_envs = []
        lookup_envs = []
        task_cls = type(self.env['project.task'])
        users_cls = type(self.env['res.users'])
        original_helper = task_cls._get_elevated_work_intervals
        original_lookup = users_cls._get_valid_work_intervals

        @staticmethod
        def helper_spy(users, start, stop):
            helper_envs.append(users.env.su)
            return original_helper(users, start, stop)

        def lookup_spy(users, start, end, calendars=None):
            lookup_envs.append(users.env.su)
            return original_lookup(users, start, end, calendars=calendars)

        with mock.patch.object(
            task_cls, '_get_elevated_work_intervals', helper_spy
        ), mock.patch.object(users_cls, '_get_valid_work_intervals', lookup_spy):
            hours = planner_task._get_planned_window_hours()
        self.assertTrue(helper_envs)
        self.assertEqual(set(helper_envs), {False})
        self.assertTrue(lookup_envs)
        self.assertEqual(set(lookup_envs), {True})
        self.assertGreater(hours, 0.0)

    def test_a1_fallbacks_and_cancel_unchanged(self):
        monday = self._workday((0 - datetime.now().weekday()) % 7 or 7, 9)
        tuesday = monday + timedelta(days=1)
        unassigned = self._task('R1 Nobody', planned_date_begin=monday, date_deadline=tuesday)
        self.assertAlmostEqual(unassigned.allocated_hours, 4.0, places=2)
        multi = self._task(
            'R1 Two People',
            user_ids=[Command.link(self.assignee.id), Command.link(self.planner.id)],
            planned_date_begin=monday, date_deadline=tuesday,
        )
        self.assertAlmostEqual(multi.allocated_hours, 4.0, places=2)
        future = self._task('R1 Future Cancel', planned_date_begin=monday,
                            date_deadline=tuesday)
        future.write({'state': '1_canceled'})
        self.assertFalse(future.planned_date_begin)
        self.assertFalse(future.date_deadline)

    def test_a2_deadline_search_joined_parent_task_domain(self):
        task = self._task('R1 Gantt Task')
        domain = [
            '|', ('id', '=', task.id), ('parent_id.name', '=', 'no-such-parent'),
        ]
        payload = self.env['project.task'].with_context(task_domain=domain).get_all_deadlines()
        project_ids = [entry['id'] for entry in payload['projects']]
        self.assertEqual(project_ids.count(self.project.id), 1)
        self.assertEqual(len(project_ids), 1)
        # A domain matching no task returns no project and no milestone.
        empty_domain = [
            '|', ('id', '=', -1), ('parent_id.name', '=', 'no-such-parent'),
        ]
        empty_payload = self.env['project.task'].with_context(
            task_domain=empty_domain).get_all_deadlines()
        self.assertEqual(empty_payload, {'projects': [], 'milestones': []})
        # Without a task domain the baseline lists every active project.
        baseline = self.env['project.task'].get_all_deadlines()
        self.assertIn(self.project.id, [entry['id'] for entry in baseline['projects']])
        # The same domain can arrive as its literal string form.
        as_string = self.env['project.task'].with_context(
            task_domain=str(domain)).get_all_deadlines()
        self.assertEqual([e['id'] for e in as_string['projects']], [self.project.id])

    def test_a3_task_gantt_undo_label_is_translated(self):
        # The task Gantt Undo toast is built by the timeline editor's translation helper.
        editor = os.path.join(
            odoo.modules.module.get_module_path('web_gantt'),
            'static', 'src', 'timeline_editor.js',
        )
        with open(editor, encoding='utf-8') as handle:
            source = handle.read()
        self.assertIn('from "@web/core/l10n/translation"', source)
        self.assertIn('_t("Undo")', source)
        # The Auto Plan toast Undo label goes through the same translation service.
        mixin = os.path.join(
            odoo.modules.module.get_module_path('project_enterprise'),
            'static', 'src', 'auto_plan_controller_mixin.js',
        )
        with open(mixin, encoding='utf-8') as handle:
            mixin_source = handle.read()
        self.assertIn('import { _t } from "@web/core/l10n/translation"', mixin_source)
        self.assertIn('name: _t("Undo")', mixin_source)
