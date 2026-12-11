# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Automation Rules based on Employee Contracts",
    "version": "20.0.1.0.0",
    "category": "Human Resources",
    "summary": "Schedule day-based automation rules using employee contract calendars",
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": ["base_automation", "hr"],
    "data": [
        "views/automation_schedule_views.xml",
    ],
    "installable": True,
    "auto_install": True,
    "application": False,
}
