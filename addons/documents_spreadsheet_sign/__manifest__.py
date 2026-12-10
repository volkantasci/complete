# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Spreadsheet Sign",
    "version": "20.0.1.0.0",
    "category": "Hidden",
    "summary": "Export completed signature field values into multi-sheet Documents spreadsheets",
    "license": "AGPL-3",
    "author": "Complete contributors",
    "depends": ["documents_spreadsheet", "sign"],
    "installable": True,
    "auto_install": True,
    "application": False,
    "data": [
        "views/sign_request_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "documents_spreadsheet_sign/static/src/template_editor_export.js",
            "documents_spreadsheet_sign/static/src/template_editor_export.xml",
        ],
    },
}
