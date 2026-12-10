# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Helpdesk Knowledge",
    "summary": "Connects Helpdesk teams and Help Center search with published Knowledge articles",
    "version": "20.0.1.0.0",
    "category": "Services/Helpdesk",
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": ["website_helpdesk", "knowledge", "website_knowledge"],
    "auto_install": True,
    "application": False,
    "installable": True,
    "data": [
        "data/helpdesk_knowledge_data.xml",
        "views/knowledge_helpdesk_views.xml",
        "views/knowledge_helpdesk_templates.xml",
    ],
}
