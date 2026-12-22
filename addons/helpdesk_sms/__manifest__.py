# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Helpdesk - SMS",
    "summary": "Send stage-triggered and bulk SMS from Helpdesk tickets",
    "version": "20.0.1.0.0",
    "category": "Services/Helpdesk",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["helpdesk", "sms"],
    "auto_install": True,
    "data": [
        "security/ir.access.csv",
        "views/helpdesk_stage_views.xml",
        "views/helpdesk_ticket_views.xml",
    ],
    "installable": True,
    "application": False,
}
