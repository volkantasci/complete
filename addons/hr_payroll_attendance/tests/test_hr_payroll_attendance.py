# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, time, timedelta  # att-bridge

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

    def test_a42_start_payrun_warning_uses_attendance_helper(self):  # att-bridge
        scheduled_employee = self.env["hr.employee"].create(  # att-bridge
            {"name": "Scheduled Employee", "attendance_based": False}
        )
        attendance_employee = self.env["hr.employee"].create(  # att-bridge
            {"name": "Tracked Employee", "attendance_based": True}
        )
        scheduled_version = self.env["hr.version"].create(  # att-bridge
            {
                "name": "Scheduled Version",
                "employee_id": scheduled_employee.id,
                "date_version": self.today + timedelta(days=1),
            }
        )
        tracked_version = self.env["hr.version"].create(  # att-bridge
            {
                "name": "Tracked Version",
                "employee_id": attendance_employee.id,
                "date_version": self.today + timedelta(days=1),
                "attendance_based": True,
            }
        )
        self.assertFalse(scheduled_version.has_attendance_worked_time())  # att-bridge
        self.assertTrue(tracked_version.has_attendance_worked_time())  # att-bridge
        draft_scheduled = self.env["hr.attendance"].create(  # att-bridge
            {
                "employee_id": scheduled_employee.id,
                "check_in": datetime.combine(self.today, time(9, 0)),
                "state": "draft",
            }
        )
        draft_scheduled.write({"state": "draft"})  # att-bridge
        self.env["hr.attendance"].create(  # att-bridge
            {
                "employee_id": attendance_employee.id,
                "check_in": datetime.combine(self.today, time(9, 0)),
                "state": "draft",
            }
        ).write({"state": "draft"})
        run = self.env["hr.payslip.run"].new(  # att-bridge
            {
                "date_start": self.today,
                "date_end": self.today,
                "company_id": self.env.company.id,
            }
        )
        warnings = run._get_unapproved_attendance_warnings(  # att-bridge
            versions=scheduled_version | tracked_version
        )
        self.assertEqual(len(warnings), 1)  # att-bridge
        self.assertEqual(warnings[0]["name"], "Attendances to Review")  # att-bridge
        self.assertEqual(warnings[0]["res_ids"], draft_scheduled.ids)  # att-bridge
        self.assertEqual(warnings[0]["button_name"], "Record Time")  # att-bridge

    def test_a43_attendance_count_groups_multiple_payslips(self):  # att-bridge
        second_employee = self.env["hr.employee"].create(  # att-bridge
            {"name": "Attendance Bridge Employee 2", "attendance_based": True}  # att-bridge
        )
        day_one = self.today.replace(day=1)  # att-bridge
        day_two = day_one + timedelta(days=1)  # att-bridge
        day_three = day_one + timedelta(days=2)  # att-bridge
        day_four = day_one + timedelta(days=3)  # att-bridge
        for employee, days in (  # att-bridge
            (self.employee, (day_one, day_three, day_four)),
            (second_employee, (day_two,)),
        ):
            for day in days:
                self.env["hr.attendance"].create(  # att-bridge
                    {
                        "employee_id": employee.id,  # att-bridge
                        "check_in": datetime.combine(day, time(9, 0)),  # att-bridge
                        "check_out": datetime.combine(day, time(17, 0)),  # att-bridge
                    }
                )
        first_period = self.env["hr.payslip"].new(  # att-bridge
            {
                "employee_id": self.employee.id,  # att-bridge
                "date_from": day_one,
                "date_to": day_two,
            }
        )
        second_period = self.env["hr.payslip"].new(  # att-bridge
            {
                "employee_id": self.employee.id,  # att-bridge
                "date_from": day_three,
                "date_to": day_four,
            }
        )
        other_employee_slip = self.env["hr.payslip"].new(  # att-bridge
            {
                "employee_id": second_employee.id,  # att-bridge
                "date_from": day_one,
                "date_to": day_two,
            }
        )
        slips = first_period | second_period | other_employee_slip
        slips._compute_attendance_count()  # att-bridge
        linked = slips._get_attendance_by_payslip()  # att-bridge
        self.assertEqual(first_period.attendance_count, 1)  # att-bridge
        self.assertEqual(second_period.attendance_count, 2)  # att-bridge
        self.assertEqual(other_employee_slip.attendance_count, 1)  # att-bridge
        self.assertEqual(  # att-bridge
            [check_in.date() for check_in in linked[first_period].mapped("check_in")],
            [day_one],
        )
        self.assertEqual(  # att-bridge
            sorted(
                check_in.date()
                for check_in in linked[second_period].mapped("check_in")
            ),
            [day_three, day_four],
        )
