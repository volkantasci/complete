# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Complete Spreadsheets",
    "version": "20.0.1.0.0",
    "category": "Productivity/Documents",
    "summary": "Interactive editable spreadsheets with live Odoo data and dashboard publishing",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["spreadsheet", "spreadsheet_account", "spreadsheet_dashboard", "mail"],
    "data": [
        "security/ir.access.csv",
        "views/complete_spreadsheet_views.xml",
    ],
    "assets": {
        "spreadsheet.o_spreadsheet": [
            "complete_spreadsheet/static/src/bundle/spreadsheet_editor_action.js",
            "complete_spreadsheet/static/src/bundle/spreadsheet_editor_action.xml",
        ],
        "web.assets_backend": [
            "complete_spreadsheet/static/src/assets/editor_action_loader.js",
            "complete_spreadsheet/static/src/assets/editor_action.scss",
        ],
    },
    "installable": True,
    "application": True,
}
