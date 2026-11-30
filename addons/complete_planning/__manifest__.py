# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Complete Resource & Shift Planning",
    "summary": (
        "Gantt shift scheduling, open shifts, overlap conflict detection, week copying, "
        "and schedule publishing for Odoo 20 Community"
    ),
    "version": "20.0.1.0.0",
    "category": "Services/Planning",
    "license": "AGPL-3",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "depends": ["web_gantt", "hr", "resource", "mail"],
    "data": [
        "security/planning_security.xml",
        "security/ir.access.csv",
        "views/planning_views.xml",
    ],
    "installable": True,
    "application": False,
}
