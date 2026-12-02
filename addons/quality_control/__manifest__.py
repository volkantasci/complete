# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Quality",
    "summary": "Quality Control Points, Inspections, SPC, and Quality Alerts",
    "version": "20.0.1.0.0",
    "category": "Supply Chain/Quality",
    "sequence": 150,
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["quality", "stock"],
    "data": [
        "security/ir.access.csv",
        "wizard/quality_check_wizard_views.xml",
        "wizard/on_demand_quality_check_wizard_views.xml",
        "views/quality_alert_team_views.xml",
        "views/quality_point_views.xml",
        "views/quality_check_views.xml",
        "views/quality_alert_views.xml",
        "views/stock_picking_views.xml",
        "views/product_views.xml",
        "views/stock_lot_views.xml",
        "views/quality_menus.xml",
        "report/quality_worksheet_report.xml",
    ],
    "demo": [
        "demo/quality_demo.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "quality_control/static/src/scss/quality.scss",
        ],
    },
    "installable": True,
    "application": True,
}
