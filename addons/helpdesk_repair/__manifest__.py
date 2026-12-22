# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Helpdesk Repair",
    "summary": "Create and track repair orders directly from helpdesk tickets",
    "version": "20.0.1.0.0",
    "category": "Services/Helpdesk",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["helpdesk_stock", "repair"],
    "auto_install": False,
    "application": False,
    "installable": True,
    "data": [
        "views/helpdesk_repair_views.xml",
    ],
}
