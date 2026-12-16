# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tests.common import TransactionCase


class AttendancePayrollInstallCase(TransactionCase):
    def test_hr_payroll_attendance_installs_by_itself(self):
        module = self.env["ir.module.module"].search(
            [("name", "=", "hr_payroll_attendance")]
        )
        self.assertEqual(module.state, "installed")
        self.assertTrue(module.auto_install)
        self.assertFalse(module.application)
        self.assertEqual(
            set(module.dependencies_id.mapped("name")),
            {
                "hr_attendance_gantt",
                "hr_holidays_attendance",
                "hr_payroll",
            },
        )
        self.assertTrue(
            self.env["hr.attendance"]._fields.get(
                "category_options_ids"
            )
        )
        self.assertTrue(
            self.env["hr.attendance"]._fields.get("payslip_id")
        )
        self.assertTrue(
            self.env["hr.employee"]._fields.get("attendance_based")
        )
        self.assertTrue(
            self.env["hr.version"]._fields.get("attendance_based")
        )
        self.assertTrue(
            self.env["hr.payslip"]._fields.get("attendance_count")
        )
