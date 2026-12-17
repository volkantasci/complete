# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Inventory Enterprise",  # stock-ent
    "summary": "Warehouse analysis views (pivot, graph, cohort) and a transfer map view "
    "with shared partner popups",  # stock-ent
    "version": "20.0.1.0.0",
    "category": "Inventory/Reporting",  # stock-ent
    "author": "Complete contributors",  # stock-ent
    "website": "https://github.com/volkantasci/complete",  # stock-ent
    "license": "AGPL-3",
    "depends": [
        "stock",
        "web_cohort",
        "web_map",
    ],
    "auto_install": ["stock"],  # stock-ent
    "installable": True,
    "application": False,
    "data": [
        "security/ir.access.csv",
        "views/stock_report_views.xml",  # stock-ent
        "views/stock_move_views.xml",  # stock-ent
        "views/stock_map_views.xml",  # stock-ent
        "views/res_config_settings_views.xml",  # stock-ent
    ],
    "assets": {
        "web.assets_backend_lazy": [  # stock-ent
            "stock_enterprise/static/src/stock_map.js",  # stock-ent
            "stock_enterprise/static/src/stock_map_templates.xml",  # stock-ent
            "stock_enterprise/static/src/stock_map.scss",  # stock-ent
        ],
        "web.assets_backend_lazy_dark": [  # stock-ent
            "stock_enterprise/static/src/stock_map.dark.scss",  # stock-ent
        ],
    },
}
