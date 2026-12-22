# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Helpdesk Time Off",
    "summary": "Skip agents on time off when tickets are assigned automatically",
    "version": "20.0.1.0.0",
    "category": "Services/Helpdesk",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["helpdesk", "hr_holidays_gantt"],
    "auto_install": True,
    "data": [
        "views/helpdesk_team_views.xml",
    ],
    "installable": True,
    "application": False,
}
