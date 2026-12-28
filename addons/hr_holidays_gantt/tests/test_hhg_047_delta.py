# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestHhg047Delta(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.plain_user = cls.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'HHG Plain Employee',
            'login': 'hhg_plain_047',
            'company_id': cls.company.id,
            'company_ids': [Command.set([cls.company.id])],
            'group_ids': [Command.set([
                cls.env.ref('base.group_user').id,
                cls.env.ref('hr_holidays.group_hr_holidays_employee').id,
            ])],
        })
        cls.calendar = cls.env['resource.calendar'].create({
            'name': 'HHG 047 40h',
            'company_id': cls.company.id,
            'attendance_ids': [
                Command.create({'dayofweek': str(d), 'hour_from': 8.0, 'hour_to': 16.0})
                for d in range(5)
            ],
        })
        cls.employee = cls.env['hr.employee'].create({
            'name': 'HHG Plain Employee',
            'user_id': cls.plain_user.id,
            'company_id': cls.company.id,
            'resource_calendar_id': cls.calendar.id,
            'contract_date_start': '2026-01-01',
            'date_version': '2026-01-01',
        })
        cls.hour_type = cls.env['hr.work.entry.type'].create({
            'name': 'HHG 047 Hourly',
            'code': 'HHG047H',
            'display_code': 'H47',
            'color': 7,
            'request_unit': 'hour',
            'unit_of_measure': 'hour',
            'requires_allocation': False,
            'leave_validation_type': 'hr',
            'count_as': 'absence',
        })

    def test_a6_new_time_off_view_configuration(self):
        view = self.env.ref('hr_holidays_gantt.hr_leave_gantt_view')
        arch = self.env['hr.leave'].get_view(view_id=view.id, view_type='gantt')['arch']
        form_view = self.env.ref(
            'hr_holidays.hr_leave_view_form_dashboard_manager_new_time_off')
        self.assertIn(f'form_view_id="{form_view.id}"', arch)
        report = self.env.ref('hr_holidays_gantt.hhg_report_gantt_view')
        report_arch = self.env['hr.leave.report.calendar'].get_view(
            view_id=report.id, view_type='gantt')['arch']
        self.assertIn('create="0"', report_arch)

    def test_a10_hourly_full_day_request_by_plain_employee(self):
        leave = self.env['hr.leave'].with_user(self.plain_user).create({
            'employee_id': self.employee.id,
            'work_entry_type_id': self.hour_type.id,
            'request_date_from': '2026-12-01',
            'request_date_to': '2026-12-01',
            'request_duration': 'full',
        })
        self.assertEqual(leave.request_hour_from, 8.0)
        self.assertEqual(leave.request_hour_to, 16.0)
