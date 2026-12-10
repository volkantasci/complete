# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Documents Spreadsheet",
    "version": "20.0.1.0.0",
    "category": "Productivity/Documents",
    "summary": "Collaborative spreadsheets, templates, XLSX/CSV import, and snapshots in Documents",
    "license": "AGPL-3",
    "author": "Complete contributors",
    "depends": ["documents", "spreadsheet_edition", "base_import"],
    "installable": True,
    "auto_install": ["documents"],
    "application": False,
    "data": [
        "security/ir.access.csv",
        "views/documents_views.xml",
        "views/spreadsheet_template_views.xml",
        "views/spreadsheet_contributor_views.xml",
        "views/wizard_views.xml",
        "views/res_config_settings_views.xml",
        "views/portal_templates.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "documents_spreadsheet/static/src/assets/**/*.js",
            "documents_spreadsheet/static/src/assets/**/*.xml",
            "documents_spreadsheet/static/src/assets/documents_spreadsheet.scss",
        ],
        "web.assets_web_dark": [
            "documents_spreadsheet/static/src/assets/documents_spreadsheet.dark.scss",
        ],
        "spreadsheet.o_spreadsheet": [
            "documents_spreadsheet/static/src/bundle/**/*.js",
            "documents_spreadsheet/static/src/bundle/**/*.xml",
        ],
        "spreadsheet.public_spreadsheet": [
            "documents_spreadsheet/static/src/bundle/external_share_guard.js",
            "documents_spreadsheet/static/src/public/public_share_guard.js",
        ],
    },
}
