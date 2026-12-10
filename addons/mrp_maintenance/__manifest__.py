# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Maintenance - MRP",
    "version": "20.0.1.0.0",
    "category": "Supply Chain/Manufacturing",
    "summary": "Work center maintenance planning, blocking leaves, and Shop Floor trigger",
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": [
        "maintenance_enterprise",
        "stock_maintenance",
        "mrp_workorder",
    ],
    "data": [
        "data/mrp_maintenance_data.xml",
        "views/mrp_maintenance_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "mrp_maintenance/static/src/shop_floor_maintenance.js",
        ],
    },
    "uninstall_hook": "uninstall_hook",
    "installable": True,
    "auto_install": True,
    "application": False,
}
