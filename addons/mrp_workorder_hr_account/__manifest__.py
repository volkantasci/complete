# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Employees Cost Registration on Production",
    "summary": "Employee labor analytic entries and costs in Production Analysis",
    "version": "20.0.1.0.0",
    "category": "Supply Chain/Manufacturing",
    "sequence": 100,
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["mrp_workorder", "mrp_account_enterprise"],
    "data": [
        "views/mrp_report_views.xml",
    ],
    "installable": True,
    "auto_install": True,
    "application": False,
}
