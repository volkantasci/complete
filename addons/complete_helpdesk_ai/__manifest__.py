# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Complete Helpdesk AI Assistant",
    "summary": (
        "AI ticket triage, priority/tag/team suggestions, and customer reply drafting "
        "on Complete Helpdesk via Complete AI Gateway"
    ),
    "version": "20.0.1.0.0",
    "category": "Services/Helpdesk",
    "license": "AGPL-3",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "depends": ["complete_ai_gateway", "helpdesk"],
    "data": [
        "views/helpdesk_ticket_views.xml",
    ],
    "installable": True,
    "application": False,
}
