# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Accounting - MRP Enterprise",
    "summary": "Production Analysis cost reporting for completed manufacturing orders",
    "version": "20.0.1.0.0",
    "category": "Supply Chain/Manufacturing",
    "sequence": 100,
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "icon": "/mrp/static/description/icon.png",
    "depends": ["mrp_account"],
    "data": [
        "security/ir.access.csv",
        "views/mrp_report_views.xml",
        "views/mrp_workcenter_views.xml",
    ],
    "assets": {
        "web.report_assets_common": [
            "mrp_account_enterprise/static/src/scss/mrp_account_enterprise.scss",
        ],
    },
    "installable": True,
    "auto_install": True,
    "application": False,
}
