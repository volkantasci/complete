# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Worksheets",
    "summary": "Custom worksheet templates, checklists, customer signatures, and PDF reports",
    "version": "20.0.1.0.0",
    "category": "Services/Field Service",
    "sequence": 145,
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": [
        "base",
        "mail",
        "web",
        "fieldservice",
        "maintenance",
        "quality_control_oca",
    ],
    "data": [
        "security/ir.access.csv",
        "report/worksheet_report.xml",
        "views/worksheet_views.xml",
    ],
    "installable": True,
    "application": True,
}
