# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, time

from odoo import fields as odoo_fields
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class AttendancePayrollCase(TransactionCase):
    def setUp(self):
        super().setUp()
        self.today = odoo_fields.Date.context_today(self)
        self.employee = self.env["hr.employee"].create(
            {
                "name": "Attendance Bridge Employee",
                "attendance_based": True,
            }
        )

    def _make_attendance(self, check_out=True):
        vals = {
            "employee_id": self.employee.id,
            "check_in": datetime.combine(self.today, time.min),
        }
        if check_out:
            vals["check_out"] = datetime.combine(self.today, time.max)
        return self.env["hr.attendance"].create(vals)

    def test_attendance_open_payslip_without_covering_slip(self):
        attendance = self._make_attendance()
        # No validated payslip covers the period yet.
        self.assertFalse(attendance.payslip_id)
        with self.assertRaises(UserError):
            attendance.action_open_payslip()

    def test_attendance_count_for_period(self):
        self._make_attendance()
        slip = self.env["hr.payslip"].new(
            {
                "employee_id": self.employee.id,
                "date_from": self.today,
                "date_to": self.today,
            }
        )
        slip._compute_attendance_count()
        self.assertEqual(slip.attendance_count, 1)

    def test_draft_attendance_payrun_warning(self):
        draft = self._make_attendance(check_out=False)
        self.assertFalse(draft.check_out)
        run = self.env["hr.payslip.run"].new(
            {
                "date_start": self.today,
                "date_end": self.today,
            }
        )
        # Without linked versions or payslips the helper returns no warnings.
        warnings = run._get_unapproved_attendance_warnings(
            versions=None
        )
        self.assertEqual(warnings, [])

    def test_attendance_discrepancies_warning_seeded(self):
        warning = self.env.ref(
            "hr_payroll_attendance.hr_payroll_warning_attendance_discrepancies",
            raise_if_not_found=False,
        )
        self.assertTrue(warning)
        self.assertEqual(warning.name, "Attendance Discrepancies")
