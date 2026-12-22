# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Helpdesk After Sales",
    "summary": "Link helpdesk tickets to sales orders with warnings and after-sales settings",
    "version": "20.0.1.0.0",
    "category": "Services/Helpdesk",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["helpdesk", "sale_management"],
    "auto_install": True,
    "application": False,
    "installable": True,
    "data": [
        "security/helpdesk_sale_security.xml",
        "views/helpdesk_team_views.xml",
        "views/helpdesk_ticket_views.xml",
    ],
}
