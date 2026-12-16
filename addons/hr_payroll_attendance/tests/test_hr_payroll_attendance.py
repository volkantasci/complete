# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, time  # att-bridge

from odoo import fields as odoo_fields  # att-bridge
from odoo.exceptions import UserError  # att-bridge
from odoo.tests.common import TransactionCase, tagged  # att-bridge


@tagged("post_install", "-at_install")
class AttendancePayrollCase(TransactionCase):  # att-bridge
    def setUp(self):
        super().setUp()
        self.today = odoo_fields.Date.context_today(self)  # att-bridge
        self.employee = self.env["hr.employee"].create(  # att-bridge
            {
                "name": "Attendance Bridge Employee",  # att-bridge
                "attendance_based": True,
            }
        )

    def _make_attendance(self, check_out=True):  # att-bridge
        vals = {
            "employee_id": self.employee.id,  # att-bridge
            "check_in": datetime.combine(self.today, time(9, 0)),  # att-bridge
        }
        if check_out:
            vals["check_out"] = datetime.combine(self.today, time(17, 0))  # att-bridge
        return self.env["hr.attendance"].create(vals)  # att-bridge

    def test_attendance_open_payslip_without_covering_slip(self):  # att-bridge
        attendance = self._make_attendance()  # att-bridge
        # No validated payslip covers the period yet.
        self.assertFalse(attendance.payslip_id)  # att-bridge
        with self.assertRaises(UserError):  # att-bridge
            attendance.action_open_payslip()  # att-bridge

    def test_attendance_count_for_period(self):  # att-bridge
        self._make_attendance()
        slip = self.env["hr.payslip"].new(  # att-bridge
            {
                "employee_id": self.employee.id,  # att-bridge
                "date_from": self.today,
                "date_to": self.today,
            }
        )
        slip._compute_attendance_count()  # att-bridge
        self.assertEqual(slip.attendance_count, 1)  # att-bridge

    def test_draft_attendance_payrun_warning(self):  # att-bridge
        draft = self._make_attendance(check_out=False)  # att-bridge
        self.assertFalse(draft.check_out)  # att-bridge
        run = self.env["hr.payslip.run"].new(  # att-bridge
            {
                "date_start": self.today,
                "date_end": self.today,
            }
        )
        # Without linked versions or payslips the helper returns no warnings.
        warnings = run._get_unapproved_attendance_warnings(  # att-bridge
            versions=None
        )
        self.assertEqual(warnings, [])  # att-bridge

    def test_attendance_discrepancies_warning_seeded(self):  # att-bridge
        warning = self.env.ref(
            "hr_payroll_attendance.hr_payroll_warning_attendance_discrepancies",  # att-bridge
            raise_if_not_found=False,
        )
        self.assertTrue(warning)
        self.assertEqual(warning.name, "Attendance Discrepancies")  # att-bridge
