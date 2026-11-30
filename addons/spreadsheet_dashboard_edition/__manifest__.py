# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Spreadsheet Dashboard Edition",
    "version": "20.0.1.0.0",
    "category": "Hidden",
    "summary": "Live spreadsheet authoring and configuration editing for Dashboards",
    "license": "AGPL-3",
    "author": "Complete contributors",
    "depends": ["spreadsheet_dashboard", "spreadsheet_edition"],
    "installable": True,
    "auto_install": True,
    "data": [
        "security/ir.access.csv",
        "views/spreadsheet_dashboard_views.xml",
    ],
    "assets": {
        "spreadsheet.o_spreadsheet": [
            "spreadsheet_dashboard_edition/static/src/bundle/**/*.js",
            "spreadsheet_dashboard_edition/static/src/bundle/**/*.xml",
        ],
        "web.assets_backend": [
            "spreadsheet_dashboard_edition/static/src/assets/**/*.js",
            "spreadsheet_dashboard_edition/static/src/assets/**/*.xml",
            "spreadsheet_dashboard_edition/static/src/assets/**/*.scss",
        ],
    },
}
