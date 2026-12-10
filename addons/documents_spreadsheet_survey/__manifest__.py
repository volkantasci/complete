# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Spreadsheet Survey",
    "version": "20.0.1.0.0",
    "category": "Productivity/Documents",
    "summary": "Analyze live survey responses inside Documents spreadsheets using ODOO.SURVEY",
    "license": "AGPL-3",
    "author": "Complete contributors",
    "depends": ["documents_spreadsheet", "survey"],
    "installable": True,
    "auto_install": True,
    "application": False,
    "data": [
        "views/survey_views.xml",
    ],
    "assets": {
        "spreadsheet.o_spreadsheet": [
            "documents_spreadsheet_survey/static/src/survey_plugin.js",
            "documents_spreadsheet_survey/static/src/survey_icons.xml",
        ],
    },
}
