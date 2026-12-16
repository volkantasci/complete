# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Payroll - Attendance",
    "version": "20.0.1.0.0",
    "category": "Human Resources/Employees",
    "summary": (
        "Attendance-to-payroll bridge: payroll options, "
        "attendance-based employees, and pay run warnings"
    ),
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": [
        "hr_attendance_gantt",
        "hr_holidays_attendance",
        "hr_payroll",
    ],
    "data": [
        "data/hr_payroll_attendance_data.xml",
        "views/hr_payroll_attendance_views.xml",
    ],
    "installable": True,
    "auto_install": True,
    "application": False,
}
