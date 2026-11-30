# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Spreadsheet Edition Accounting",
    "version": "20.0.1.0.0",
    "category": "Hidden",
    "summary": "Fiscal-year metadata bridge for accounting date filters in Spreadsheet Editor",
    "license": "AGPL-3",
    "author": "Complete contributors",
    "depends": ["spreadsheet_edition", "spreadsheet_account"],
    "installable": True,
    "auto_install": True,
    "assets": {
        "spreadsheet.o_spreadsheet": [
            "spreadsheet_edition_account/static/src/bundle/**/*.js",
        ],
    },
}
