# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, time, timedelta

from odoo import Command, fields
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestProjectHolidays(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.employee_user = cls._create_user('proj_holiday_assignee')
        cls.manager_user = cls._create_user('proj_holiday_manager')
        cls.employee = cls.env['hr.employee'].create({
            'name': 'Project Holiday Assignee',
            'user_id': cls.employee_user.id,
            'company_id': cls.company.id,
        })
        cls.manager_employee = cls.env['hr.employee'].create({
            'name': 'Project Holiday Manager',
            'user_id': cls.manager_user.id,
            'company_id': cls.company.id,
        })
        cls.leave_type = cls.env['hr.work.entry.type'].create({
            'name': 'Project Holiday Leave',
            'code': 'Project Holiday Leave',
            'requires_allocation': False,
            'request_unit': 'day',
        })
        today = fields.Date.context_today(cls.env.user)
        cls.leave_day = today + timedelta(days=1)
        cls.project = cls.env['project.project'].create({
            'name': 'Project Holiday Project',
            'user_id': cls.manager_user.id,
        })
        cls.task = cls.env['project.task'].create({
            'name': 'Project Holiday Task',
            'project_id': cls.project.id,
            'user_ids': [Command.set(cls.employee_user.ids)],
            'date_deadline': datetime.combine(cls.leave_day + timedelta(days=1), time(17, 0)),
        })

    @classmethod
    def _create_user(cls, login):
        return cls.env['res.users'].create({
            'name': login.replace('_', ' ').title(),
            'login': login,
            'email': f'{login}@example.com',
            'group_ids': [Command.set([cls.env.ref('base.group_user').id])],
        })

    def _leave(self, employee, day, state=None):
        leave = self.env['hr.leave'].with_context(
            leave_fast_create=True, skip_check_validity=True, mail_create_nosubscribe=True,
        ).create({
            'name': 'Project holiday leave',
            'employee_id': employee.id,
            'work_entry_type_id': self.leave_type.id,
            'request_date_from': day,
            'request_date_to': day,
            'date_from': datetime.combine(day, time(0, 0)),
            'date_to': datetime.combine(day, time(23, 59, 59)),
        })
        if state == 'validate':
            leave.write({'state': 'validate'})
            leave._create_resource_leave()
        return leave

    def test_project_time_off_count_and_action(self):
        self.assertEqual(self.project.time_off_count, 0)
        leave = self._leave(self.employee, self.leave_day, state='validate')
        self.project.invalidate_recordset(['time_off_count'])
        self.assertEqual(self.project.time_off_count, 1)
        action = self.project.action_view_time_off()
        self.assertEqual(action['res_model'], 'hr.leave')
        employee_ids = next(
            (clause[2] for clause in action['domain'] if clause[0] == 'employee_id'), []
        )
        self.assertIn(self.employee.id, employee_ids)
        self.assertEqual(self.env['hr.leave'].search_count(action['domain']), 1)
        self.assertIn(leave, self.env['hr.leave'].search(action['domain']))

    def test_project_time_off_includes_manager_leave(self):
        self._leave(self.manager_employee, self.leave_day)
        self.project.invalidate_recordset(['time_off_count'])
        self.assertEqual(self.project.time_off_count, 1)

    def test_task_warning_lists_assignee_time_off(self):
        self.assertEqual(self.task.time_off_warning, False)
        self.assertEqual(self.task.time_off_count, 0)
        self._leave(self.employee, self.leave_day, state='validate')
        self.task.invalidate_recordset(['time_off_warning', 'time_off_count'])
        self.assertEqual(self.task.time_off_count, 1)
        self.assertIn('Project Holiday Assignee', self.task.time_off_warning)
        self.assertIn('1 request(s)', self.task.time_off_warning)

    def test_project_and_task_views_expose_time_off(self):
        project_arch = self.env['project.project'].get_view(view_type='form')['arch']
        self.assertIn('action_view_time_off', project_arch)
        task_arch = self.env['project.task'].get_view(view_type='form')['arch']
        self.assertIn('time_off_warning', task_arch)
        self.assertIn('action_view_time_off', task_arch)
