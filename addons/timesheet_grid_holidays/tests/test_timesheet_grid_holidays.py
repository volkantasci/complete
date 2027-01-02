# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, time, timedelta

from odoo import Command, fields
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestTimesheetGridHolidays(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.user = cls.env['res.users'].create({
            'name': 'Grid Holiday Employee',
            'login': 'grid_holiday_employee',
            'email': 'grid_holiday_employee@example.com',
            'tz': 'UTC',
            'group_ids': [Command.set([cls.env.ref('base.group_user').id])],
        })
        cls.employee = cls.env['hr.employee'].create({
            'name': 'Grid Holiday Employee',
            'user_id': cls.user.id,
            'company_id': cls.company.id,
        })
        cls.leave_type = cls.env['hr.work.entry.type'].create({
            'name': 'Grid Holiday Leave',
            'code': 'Grid Holiday Leave',
            'requires_allocation': False,
            'request_unit': 'day',
        })
        today = fields.Date.context_today(cls.env.user)
        cls.monday = today + timedelta(days=(7 - today.weekday()) % 7 or 7)
        cls.tuesday = cls.monday + timedelta(days=1)
        cls.saturday = cls.monday + timedelta(days=5)

    def _leave(self, day, state=None):
        leave = self.env['hr.leave'].with_context(
            leave_fast_create=True, skip_check_validity=True, mail_create_nosubscribe=True,
        ).create({
            'name': 'Grid holiday leave',
            'employee_id': self.employee.id,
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

    def test_grid_time_offs_lists_approved_and_requested_days(self):
        approved = self._leave(self.monday, state='validate')
        requested = self._leave(self.tuesday)
        result = self.env['account.analytic.line'].grid_time_offs(
            fields.Date.to_string(self.monday),
            fields.Date.to_string(self.saturday),
            [self.employee.id],
        )
        days = result[str(self.employee.id)]
        self.assertEqual(days[self.monday.isoformat()]['state'], 'approved')
        self.assertEqual(days[self.monday.isoformat()]['type'], 'Grid Holiday Leave')
        self.assertEqual(days[self.tuesday.isoformat()]['state'], 'requested')
        self.assertIn(approved.work_entry_type_id.name, days[self.monday.isoformat()]['type'])
        self.assertEqual(requested.state, 'confirm')
        self.assertNotIn(self.saturday.isoformat(), days)

    def test_grid_time_offs_adds_public_holiday(self):
        self.env['resource.calendar.leaves'].create({
            'name': 'Grid Public Holiday',
            'date_from': datetime.combine(self.tuesday, time(0, 0)),
            'date_to': datetime.combine(self.tuesday, time(23, 59, 59)),
            'company_id': self.company.id,
            'calendar_id': self.employee.resource_calendar_id.id,
        })
        result = self.env['account.analytic.line'].grid_time_offs(
            fields.Date.to_string(self.monday),
            fields.Date.to_string(self.saturday),
            [self.employee.id],
        )
        day = result[str(self.employee.id)][self.tuesday.isoformat()]
        self.assertEqual(day['state'], 'holiday')
        self.assertEqual(day['name'], 'Grid Public Holiday')

    def test_grid_time_offs_for_current_user(self):
        self._leave(self.monday, state='validate')
        result = self.env['account.analytic.line'].with_user(self.user).with_context(
            get_current_user_time_off=True,
        ).grid_time_offs(
            fields.Date.to_string(self.monday),
            fields.Date.to_string(self.saturday),
            [],
        )
        self.assertIn('me', result)
        self.assertEqual(result['me'][self.monday.isoformat()]['state'], 'approved')

    def test_grid_unavailability_still_works_with_holidays(self):
        result = self.env['account.analytic.line'].grid_unavailability(
            fields.Date.to_string(self.monday), fields.Date.to_string(self.saturday)
        )
        self.assertIsInstance(result, dict)
