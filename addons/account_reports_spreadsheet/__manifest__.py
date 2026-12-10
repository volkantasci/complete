# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Accounting Reports - Working File Spreadsheet",
    "summary": "Embedded collaborative spreadsheet attached 1-to-1 to audit working files",
    "version": "20.0.1.0.0",
    "category": "Accounting/Accounting",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["spreadsheet", "spreadsheet_edition", "account_reports"],
    "data": [
        "security/ir.access.csv",
        "data/embedded_actions.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "account_reports_spreadsheet/static/src/assets/action_loader.js",
        ],
        "spreadsheet.o_spreadsheet": [
            "account_reports_spreadsheet/static/src/bundle/working_file_sheet_action.js",
        ],
    },
    "installable": True,
    "auto_install": True,
    "application": False,
}
