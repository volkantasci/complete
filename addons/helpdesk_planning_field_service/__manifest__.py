# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Helpdesk Field Service",
    "summary": "Schedule onsite interventions from Helpdesk tickets and link reports back",
    "version": "20.0.1.0.0",
    "category": "Services/Helpdesk",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["helpdesk", "planning_field_service"],
    "auto_install": True,
    "data": [
        "data/mail_subtypes_data.xml",
        "views/helpdesk_ticket_views.xml",
        "views/helpdesk_team_views.xml",
        'views/planning_slot_views.xml',
        "views/portal_templates.xml",
    ],
    "installable": True,
    "application": False,
}
