# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Worksheet for Quality Control",
    "summary": "Property-based worksheets and validation dialogs for quality checks",
    "version": "20.0.1.0.0",
    "category": "Supply Chain/Quality",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["quality_control", "worksheet"],
    "data": [
        "security/ir.access.csv",
        "data/quality_control_worksheet_data.xml",
        "views/quality_worksheet_views.xml",
        "views/quality_point_views.xml",
        "views/quality_check_views.xml",
        "report/quality_worksheet_report.xml",
    ],
    "demo": [
        "demo/quality_worksheet_demo.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "quality_control_worksheet/static/src/quality_domain_field.scss",
            "quality_control_worksheet/static/src/quality_domain_field.js",
            "quality_control_worksheet/static/src/worksheet_validation_controller.js",
            "quality_control_worksheet/static/src/worksheet_validation_controller.xml",
        ],
    },
    "installable": True,
    "application": False,
}
