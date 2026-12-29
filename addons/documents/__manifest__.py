# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Documents",
    "summary": "Drive-style 3-pane Documents workspace, file requests, sharing, and PDF preview",
    "version": "20.0.1.0.0",
    "category": "Productivity/Documents",
    "sequence": 65,
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["base_setup", "mail", "portal", "web"],
    "data": [
        "security/documents_security.xml",
        "security/ir.access.csv",
        "data/documents_data.xml",
        "wizard/documents_wizards_views.xml",
        "views/documents_views.xml",
        "views/documents_config_views.xml",
        "views/documents_portal_templates.xml",
        "views/documents_menus.xml",
    ],
    "demo": [
        "demo/documents_demo.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "documents/static/src/scss/documents.scss",
            "documents/static/src/components/documents_share_dialog.js",
            "documents/static/src/components/documents_share_dialog.xml",
            "documents/static/src/components/documents_preview_viewer.js",
            "documents/static/src/components/documents_preview_viewer.xml",
            "documents/static/src/components/documents_details_panel.js",
            "documents/static/src/components/documents_details_panel.xml",
            "documents/static/src/views/documents_pdf_thumbnails.js",
            "documents/static/src/views/documents_workspace_views.js",
            "documents/static/src/views/documents_workspace_views.xml",
        ],
        "web.assets_web_dark": [
            "documents/static/src/scss/documents.dark.scss",
        ],
    },
    "installable": True,
    "application": True,
}
