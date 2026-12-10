# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Spreadsheet Documents",
    "version": "20.0.1.0.0",
    "category": "Productivity/Documents",
    "summary": "Promote Documents spreadsheets into managed Dashboards with thread transfer",
    "license": "AGPL-3",
    "author": "Complete contributors",
    "depends": [
        "documents_spreadsheet",
        "spreadsheet_dashboard_edition",
    ],
    "installable": True,
    "auto_install": True,
    "application": False,
    "data": [
        "security/ir.access.csv",
        "wizard/spreadsheet_document_to_dashboard_views.xml",
    ],
    "assets": {
        "spreadsheet.o_spreadsheet": [
            "spreadsheet_dashboard_documents/static/src/add_to_dashboard.js",
            "spreadsheet_dashboard_documents/static/src/add_to_dashboard.xml",
        ],
    },
}
