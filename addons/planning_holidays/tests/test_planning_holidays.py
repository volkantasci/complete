# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, time, timedelta

from odoo import Command, fields
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestPlanningHolidays(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.user = cls.env['res.users'].create({
            'name': 'Planning Holiday Employee',
            'login': 'planning_holiday_employee',
            'email': 'planning_holiday_employee@example.com',
            'group_ids': [Command.set([cls.env.ref('base.group_user').id])],
        })
        cls.employee = cls.env['hr.employee'].create({
            'name': 'Planning Holiday Employee',
            'user_id': cls.user.id,
            'company_id': cls.company.id,
        })
        cls.leave_type = cls.env['hr.work.entry.type'].create({
            'name': 'Planning Holiday Leave',
            'code': 'Planning Holiday Leave',
            'requires_allocation': False,
            'request_unit': 'day',
        })
        # Fixed future week starting next Monday so the date arithmetic is stable.
        today = fields.Date.context_today(cls.env.user)
        cls.monday = today + timedelta(days=(7 - today.weekday()) % 7 or 7)
        cls.day_start = datetime.combine(cls.monday, time(8, 0))
        cls.day_end = datetime.combine(cls.monday, time(16, 0))
        cls.slot = cls.env['planning.slot'].create({
            'resource_ids': [Command.set(cls.employee.resource_id.ids)],
            'start_datetime': cls.day_start,
            'end_datetime': cls.day_end,
            'state': '2_published',
        })

    def _leave(self, date_from, date_to):
        return self.env['hr.leave'].with_context(
            leave_fast_create=True, skip_check_validity=True, mail_create_nosubscribe=True,
        ).create({
            'name': 'Planning holiday leave',
            'employee_id': self.employee.id,
            'work_entry_type_id': self.leave_type.id,
            'request_date_from': date_from,
            'request_date_to': date_to,
            'date_from': datetime.combine(date_from, time(0, 0)),
            'date_to': datetime.combine(date_to, time(23, 59, 59)),
        })

    def _approve(self, leave):
        leave.write({'state': 'validate'})
        leave._create_resource_leave()

    def test_pending_leave_flags_slot_as_requested(self):
        leave = self._leave(self.monday, self.monday)
        self.assertEqual(leave.state, 'confirm')
        self.slot.invalidate_recordset(['on_time_off', 'time_off_warning'])
        self.assertEqual(self.slot.on_time_off, 'requested')
        self.assertIn('Planning Holiday Employee', self.slot.time_off_warning)
        self.assertIn('(not yet approved)', self.slot.time_off_warning)
        self.assertIn('Planning Holiday Leave', self.slot.time_off_warning)

    def test_approved_leave_flags_slot_and_gantt_payload(self):
        leave = self._leave(self.monday, self.monday)
        self._approve(leave)
        self.assertEqual(leave.state, 'validate')
        self.slot.invalidate_recordset(['on_time_off', 'time_off_warning'])
        self.assertEqual(self.slot.on_time_off, 'approved')
        self.assertNotIn('(not yet approved)', self.slot.time_off_warning)
        resource_id = self.employee.resource_id.id
        data = self.env['planning.slot'].get_gantt_data(
            [], ['resource_ids'], {'display_name': {}},
            start_date=fields.Datetime.to_string(self.day_start - timedelta(hours=12)),
            stop_date=fields.Datetime.to_string(self.day_end + timedelta(hours=12)),
            scale='week',
        )
        entries = data['time_offs'].get(str(resource_id)) or []
        self.assertTrue(entries)
        self.assertEqual(entries[0]['state'], 'approved')
        self.assertEqual(entries[0]['type'], 'Planning Holiday Leave')

    def test_public_holiday_flags_slot(self):
        holiday = self.env['resource.calendar.leaves'].create({
            'name': 'National Day',
            'date_from': self.day_start,
            'date_to': self.day_end,
            'company_id': self.company.id,
            'calendar_id': self.company.resource_calendar_id.id,
        })
        self.slot.invalidate_recordset(['on_time_off', 'time_off_warning'])
        self.assertEqual(self.slot.on_time_off, 'approved')
        data = self.env['planning.slot'].get_gantt_data(
            [], ['resource_ids'], {'display_name': {}},
            start_date=fields.Datetime.to_string(self.day_start - timedelta(hours=12)),
            stop_date=fields.Datetime.to_string(self.day_end + timedelta(hours=12)),
            scale='week',
        )
        entries = data['time_offs'].get(str(self.employee.resource_id.id)) or []
        self.assertTrue(
            any(
                entry['state'] == 'holiday' and entry['name'] == holiday.name
                for entry in entries
            )
        )

    def test_on_time_off_search_filter_and_views(self):
        leave = self._leave(self.monday, self.monday)
        self._approve(leave)
        slots = self.env['planning.slot'].search([('on_time_off', '!=', False)])
        self.assertIn(self.slot, slots)
        views = self.env['planning.slot'].get_views(
            [(False, 'list'), (False, 'search'), (False, 'form')]
        )
        self.assertIn('on_time_off', views['views']['list']['arch'])
        self.assertIn('name="on_time_off"', views['views']['search']['arch'])
        self.assertIn('time_off_warning', views['views']['form']['arch'])
