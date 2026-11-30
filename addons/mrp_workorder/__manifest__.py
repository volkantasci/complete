# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "MRP II",
    "summary": "Shop Floor kiosk, work order step instructions, quality checks, and live timers",
    "version": "20.0.1.0.0",
    "category": "Supply Chain",
    "sequence": 16,
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "icon": "/base/static/img/icons/mrp_workorder.png",
    "depends": [
        "mrp",
        "quality_control_oca",
        "mrp_workorder_last_worker",
        "complete_mrp_gantt",
        "web",
    ],
    "data": [
        "security/ir.access.csv",
        "views/mrp_workorder_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "mrp_workorder/static/src/scss/shop_floor.scss",
            "mrp_workorder/static/src/xml/shop_floor_app.xml",
            "mrp_workorder/static/src/js/shop_floor_app.js",
        ],
    },
    "installable": True,
    "application": True,
}
