# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Website Enterprise",
    "summary": "Enterprise website shell, configurator entries, and appointment snippets",
    "version": "20.0.1.0.0",
    "category": "Website/Website",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["web_enterprise", "website"],
    "auto_install": True,
    "application": False,
    "installable": True,
    "data": [
        "views/website_enterprise_templates.xml",
        "views/snippets/"
        "snippets.xml",
        "data/website_data.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "website_enterprise/static/src/client_actions/website_preview/new_content_systray_item_patch.js",
            "website_enterprise/static/src/scss/navbar.scss",
        ],
        "website.assets_editor": [
            "website_enterprise/static/src/scss/edit_website.scss",
        ],
    },
}
