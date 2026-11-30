# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Helpdesk",
    "summary": "Track customer support tickets, SLAs, teams, ratings, and field service",
    "version": "20.0.1.0.0",
    "category": "Services/Helpdesk",
    "sequence": 110,
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "icon": "/base/static/img/icons/helpdesk.png",
    "depends": [
        "helpdesk_mgmt",
        "helpdesk_mgmt_merge",
        "helpdesk_mgmt_project",
        "helpdesk_mgmt_rating",
        "helpdesk_mgmt_sla",
        "helpdesk_mgmt_timesheet",
        "helpdesk_mgmt_fieldservice",
        "helpdesk_type",
        "complete_helpdesk_ai",
    ],
    "installable": True,
    "application": True,
}
