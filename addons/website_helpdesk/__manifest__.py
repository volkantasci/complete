# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Website Helpdesk",
    "summary": "Public help center, unified self-service search, and online ticket submission",
    "version": "20.0.1.0.0",
    "category": "Services/Helpdesk",
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": ["helpdesk", "website"],
    "auto_install": True,
    "application": False,
    "installable": True,
    "post_init_hook": "_configure_teams",
    "data": [
        "security/ir.access.csv",
        "data/website_helpdesk_data.xml",
        "views/helpdesk_team_views.xml",
        "views/helpdesk_templates.xml",
    ],
    "assets": {
        "web.assets_frontend": [
            "website_helpdesk/static/src/scss/helpdesk_center.scss",
            "website_helpdesk/static/src/js/help_center_autocomplete.js",
        ],
        "web.assets_backend": [
            "website_helpdesk/static/src/js/menu_dialog_guard.js",
        ],
        "website.website_builder_assets": [
            "website_helpdesk/static/src/js/form_editor_registry.js",
        ],
    },
}
