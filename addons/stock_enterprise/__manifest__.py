# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Inventory Enterprise",
    "summary": "Warehouse analysis views (pivot, graph, cohort) and a transfer map view "
    "with shared partner popups",
    "version": "20.0.1.0.0",
    "category": "Inventory/Reporting",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": [
        "stock",
        "web_cohort",
        "web_map",
    ],
    "auto_install": ["stock"],
    "installable": True,
    "application": False,
    "data": [
        "security/ir.access.csv",
        "views/stock_report_views.xml",
        "views/stock_move_views.xml",
        "views/stock_map_views.xml",
        "views/res_config_settings_views.xml",
    ],
    "assets": {
        "web.assets_backend_lazy": [
            "stock_enterprise/static/src/stock_map.js",
            "stock_enterprise/static/src/stock_map_templates.xml",
            "stock_enterprise/static/src/stock_map.scss",
        ],
        "web.assets_backend_lazy_dark": [
            "stock_enterprise/static/src/stock_map.dark.scss",
        ],
    },
}
