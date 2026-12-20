# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "ESG HR",
    "summary": "Social ESG HR bridge with sex parity, pay gap, and workforce disclosure tables",
    "version": "20.0.1.0.0",
    "category": "Human Resources/ESG",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": [
        "esg",
        "hr",
    ],
    "data": [
        "security/ir.access.csv",
        "views/esg_employee_report_views.xml",
        "views/esg_menus.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "esg_hr/static/src/components/dashboard/*",
        ],
    },
    "application": False,
    "auto_install": True,
    "installable": True,
}
