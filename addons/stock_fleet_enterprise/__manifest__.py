# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Stock Transport Enterprise",
    "version": "20.0.1.0.0",
    "category": "Supply Chain/Inventory",
    "summary": "Dispatches Gantt timeline, Plan Batch modal, and Map view for Batches",
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": [
        "web_map",
        "web_gantt",
        "stock_fleet",
    ],
    "data": [
        "views/stock_picking_batch_views.xml",
        "data/stock_fleet_data.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "stock_fleet_enterprise/static/src/stock_picking_batch_gantt.js",
        ],
        "web.assets_backend_lazy": [
            "stock_fleet_enterprise/static/src/stock_picking_batch_map.js",
        ],
    },
    "uninstall_hook": "uninstall_hook",
    "installable": True,
    "auto_install": True,
    "application": False,
}
