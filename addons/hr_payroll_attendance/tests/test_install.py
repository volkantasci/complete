# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tests.common import TransactionCase  # att-bridge


class AttendancePayrollInstallCase(TransactionCase):  # att-bridge
    def test_hr_payroll_attendance_installs_by_itself(self):  # att-bridge
        module = self.env["ir.module.module"].search(  # att-bridge
            [("name", "=", "hr_payroll_attendance")]  # att-bridge
        )
        self.assertEqual(module.state, "installed")  # att-bridge
        self.assertTrue(module.auto_install)  # att-bridge
        self.assertFalse(module.application)  # att-bridge
        self.assertEqual(
            set(module.dependencies_id.mapped("name")),  # att-bridge
            {
                "hr_attendance_gantt",
                "hr_holidays_attendance",
                "hr_payroll",
            },
        )
        self.assertTrue(
            self.env["hr.attendance"]._fields.get(  # att-bridge
                "category_options_ids"
            )
        )
        self.assertTrue(
            self.env["hr.attendance"]._fields.get("payslip_id")  # att-bridge
        )
        self.assertTrue(
            self.env["hr.employee"]._fields.get("attendance_based")  # att-bridge
        )
        self.assertTrue(
            self.env["hr.version"]._fields.get("attendance_based")  # att-bridge
        )
        self.assertTrue(
            self.env["hr.payslip"]._fields.get("attendance_count")  # att-bridge
        )
