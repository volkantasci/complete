# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Shop Floor",
    "summary": (
        "Fullscreen touch kiosk for manufacturing orders, work orders, "
        "live operator timers, and step instructions"
    ),
    "version": "20.0.2.0.0",
    "category": "Supply Chain",
    "sequence": 16,
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "icon": "/base/static/img/icons/mrp_workorder.png",
    "depends": [
        "mrp",
        "quality",
        "stock",
        "barcodes",
        "hr",
        "web",
        "web_enterprise",
    ],
    "data": [
        "security/mrp_workorder_security.xml",
        "security/ir.access.csv",
        "data/step_types_data.xml",
        "views/res_config_settings_views.xml",
        "views/stock_picking_type_views.xml",
        "views/mrp_workcenter_views.xml",
        "views/quality_step_views.xml",
        "views/mrp_routing_bom_views.xml",
        "views/mrp_production_workorder_views.xml",
        "views/wizard_views.xml",
        "views/shop_floor_menus.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "mrp_workorder/static/src/scss/shop_floor.scss",
            "mrp_workorder/static/src/xml/shop_floor_templates.xml",
            "mrp_workorder/static/src/js/shop_floor_helpers.js",
            "mrp_workorder/static/src/js/shop_floor_dialogs.js",
            "mrp_workorder/static/src/js/shop_floor_action.js",
        ],
        "web.assets_web_dark": [
            "mrp_workorder/static/src/scss/shop_floor.dark.scss",
        ],
    },
    "post_init_hook": "post_init_shop_floor_defaults",
    "installable": True,
    "application": True,
}
