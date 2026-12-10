# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Helpdesk: Help Center",
    "summary": "Connects Helpdesk teams and tickets with Website Community Forums",
    "version": "20.0.1.0.0",
    "category": "Services/Helpdesk",
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": ["website_forum", "website_helpdesk"],
    "auto_install": True,
    "application": False,
    "installable": True,
    "data": [
        "security/ir.access.csv",
        "wizards/share_forum_wizard_views.xml",
        "views/forum_helpdesk_views.xml",
        "views/forum_helpdesk_templates.xml",
    ],
    "assets": {
        "web.assets_frontend": [
            "website_helpdesk_forum/static/src/js/create_ticket_forum.js",
        ],
    },
}
