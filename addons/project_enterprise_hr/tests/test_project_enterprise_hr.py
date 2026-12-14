# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, time, timedelta

from odoo import Command, fields
from odoo.tests import TransactionCase


class TestProjectEnterpriseHr(TransactionCase):
    """A8: HR contract working periods and the employee resource binding."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.tz = 'UTC'
        cls.project = cls.env['project.project'].create({'name': 'PEHR Project'})
        cls.user = cls.env['res.users'].create({
            'name': 'PEHR Assignee',
            'login': 'pehr_assignee@example.com',
        })
        cls.employee = cls.env['hr.employee'].create({
            'name': 'PEHR Employee',
            'user_id': cls.user.id,
        })
        # A8: the HR contract starts next Wednesday and stays open-ended.
        today = fields.Date.context_today(cls.env.user)
        cls.contract_start = today + timedelta(days=(2 - today.weekday()) % 7 or 7)
        cls.employee.create_contract(cls.contract_start)
        cls.overlapping_stop = today + timedelta(days=30)
        # Unscheduled task: the A8 contract keys on the requested Gantt range,
        # and an open task without dates expands the assignee rows just the
        # same, keeping the fixture independent of the planned-window hours.
        cls.task = cls.env['project.task'].create({
            'name': 'PEHR Task',
            'project_id': cls.project.id,
            'user_ids': [Command.link(cls.user.id)],
        })

    def _task_gantt(self, start, stop):
        """Task Gantt answer grouped by assignee over ``[start, stop]``."""
        return self.env['project.task'].get_gantt_data(
            [], ['user_ids'], {'display_name': {}},
            start_date=fields.Datetime.to_string(start),
            stop_date=fields.Datetime.to_string(stop),
            scale='month',
        )

    def test_employee_resource_binding(self):
        resource = self.user._get_project_task_resource()
        self.assertTrue(resource)
        self.assertEqual(resource, self.employee.resource_id)
        plain = self.env['res.users'].create({
            'name': 'PEHR Plain',
            'login': 'pehr_plain@example.com',
        })
        self.assertFalse(plain._get_project_task_resource())

    def test_task_gantt_working_periods_overlap_contract(self):
        result = self._task_gantt(
            fields.Date.context_today(self.env.user), self.overlapping_stop)
        periods = result['working_periods'][str(self.user.id)]
        self.assertEqual(len(periods), 1)
        self.assertEqual(
            periods[0],
            [fields.Date.to_string(self.contract_start) + ' 00:00:00', False],
        )

    def test_task_gantt_working_periods_before_contract(self):
        result = self._task_gantt(
            self.contract_start - timedelta(days=14),
            self.contract_start - timedelta(days=1),
        )
        self.assertEqual(result['working_periods'][str(self.user.id)], [])

    def test_archived_employee_keeps_working_periods(self):
        self.employee.active = False
        result = self._task_gantt(
            fields.Date.context_today(self.env.user), self.overlapping_stop)
        periods = result['working_periods'][str(self.user.id)]
        self.assertEqual(len(periods), 1)

    def test_project_gantt_working_periods(self):
        self.project.write({'user_id': self.user.id})
        result = self.env['project.project'].get_gantt_data(
            [], ['user_id'], {'display_name': {}},
            start_date=fields.Datetime.to_string(
                fields.Date.context_today(self.env.user)),
            stop_date=fields.Datetime.to_string(self.overlapping_stop),
            scale='month',
        )
        periods = result['working_periods'][str(self.user.id)]
        self.assertEqual(len(periods), 1)
        self.assertEqual(
            periods[0],
            [fields.Date.to_string(self.contract_start) + ' 00:00:00', False],
        )

    def test_closed_contract_period_end(self):
        # Close the fixture contract two weeks out: the period then ends at
        # the end of the contract's last day, converted to UTC.
        later = self.contract_start + timedelta(days=14)
        version = self.employee.version_ids.filtered(
            lambda v: v.contract_date_start == self.contract_start)
        version.write({'contract_date_end': later - timedelta(days=1)})
        result = self._task_gantt(
            self.contract_start - timedelta(days=2),
            self.contract_start + timedelta(days=5),
        )
        periods = result['working_periods'][str(self.user.id)]
        self.assertEqual(len(periods), 1)
        expected_end = datetime.combine(
            later - timedelta(days=1), time(23, 59, 59))
        self.assertEqual(
            periods[0],
            [
                fields.Date.to_string(self.contract_start) + ' 00:00:00',
                fields.Datetime.to_string(expected_end),
            ],
        )