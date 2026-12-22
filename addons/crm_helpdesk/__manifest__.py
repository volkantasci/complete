# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Helpdesk - CRM",
    "summary": "Convert CRM leads into helpdesk tickets and tickets into leads or opportunities",
    "version": "20.0.1.0.0",
    "category": "Services/Helpdesk",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["crm", "helpdesk"],
    "auto_install": True,
    "data": [
        "security/ir.access.csv",
        "wizard/crm_lead_convert2ticket_views.xml",
        "wizard/helpdesk_ticket_to_lead_views.xml",
        "views/crm_lead_views.xml",
        "views/helpdesk_ticket_views.xml",
    ],
    "installable": True,
    "application": False,
}
