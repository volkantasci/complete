# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Helpdesk Account",
    "summary": "Credit-note refunds from helpdesk tickets with portal links and status tracking",
    "version": "20.0.1.0.0",
    "category": "Services/Helpdesk",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["helpdesk_sale", "account"],
    "auto_install": False,
    "application": False,
    "installable": True,
    "data": [
        "data/helpdesk_account_data.xml",
        "views/helpdesk_account_views.xml",
        "views/helpdesk_account_portal_templates.xml",
    ],
}
