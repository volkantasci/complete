# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Spreadsheet Edition",
    "version": "20.0.1.0.0",
    "category": "Hidden",
    "summary": "Collaborative spreadsheet editing, Odoo data panels, comments, and history",
    "license": "AGPL-3",
    "author": "Complete contributors",
    "depends": ["spreadsheet", "mail", "web_enterprise"],
    "installable": True,
    "auto_install": True,
    "data": [
        "security/ir.access.csv",
        "views/mail_notification_layout.xml",
        "views/spreadsheet_revision_views.xml",
    ],
    "assets": {
        "spreadsheet.o_spreadsheet": [
            "spreadsheet_edition/static/src/bundle/**/*.js",
            "spreadsheet_edition/static/src/bundle/**/*.xml",
            ("remove", "spreadsheet_edition/static/src/bundle/public_spreadsheet/**/*"),
        ],
        "spreadsheet.public_spreadsheet": [
            "spreadsheet_edition/static/src/assets/collaborative_service.js",
            "spreadsheet_edition/static/src/bundle/public_spreadsheet/**/*",
        ],
        "web.assets_backend": [
            "spreadsheet_edition/static/src/assets/**/*.js",
            "spreadsheet_edition/static/src/assets/**/*.xml",
            "spreadsheet_edition/static/src/assets/spreadsheet_edition.scss",
            ("remove", "spreadsheet_edition/static/src/assets/view_insertions/graph_insert.*"),
            ("remove", "spreadsheet_edition/static/src/assets/view_insertions/pivot_insert.*"),
        ],
        "web.assets_backend_lazy": [
            "spreadsheet_edition/static/src/assets/view_insertions/graph_insert.*",
            "spreadsheet_edition/static/src/assets/view_insertions/pivot_insert.*",
        ],
        "web.assets_web_dark": [
            "spreadsheet_edition/static/src/assets/spreadsheet_edition.dark.scss",
        ],
    },
}
