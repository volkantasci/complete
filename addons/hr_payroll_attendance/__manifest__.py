# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Payroll - Attendance",  # att-bridge
    "version": "20.0.1.0.0",
    "category": "Human Resources/Employees",  # att-bridge
    "summary": (
        "Attendance-to-payroll bridge: payroll options, "  # att-bridge
        "attendance-based employees, and pay run warnings"  # att-bridge
    ),
    "author": "Complete contributors",  # att-bridge
    "license": "AGPL-3",
    "depends": [
        "hr_attendance_gantt",
        "hr_holidays_attendance",
        "hr_payroll",
    ],
    "data": [
        "data/hr_payroll_attendance_data.xml",  # att-bridge
        "views/hr_payroll_attendance_views.xml",  # att-bridge
    ],
    "installable": True,
    "auto_install": True,
    "application": False,
}
