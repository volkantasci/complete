# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Worksheet for Maintenance",
    "summary": "Property-based worksheets and PDF reports for maintenance requests",
    "version": "20.0.1.0.0",
    "category": "Supply Chain/Maintenance",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["maintenance", "worksheet"],
    "data": [
        "security/ir.access.csv",
        "views/maintenance_worksheet_views.xml",
        "views/maintenance_request_views.xml",
        "report/maintenance_worksheet_report_views.xml",
    ],
    "demo": [
        "demo/maintenance_worksheet_demo.xml",
    ],
    "installable": True,
    "application": False,
}
