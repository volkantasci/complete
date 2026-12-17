# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Master Production Schedule",
    "summary": (
        "Interactive period-based master production schedule workspace with "
        "multi-level BoM demand propagation and replenishment"
    ),
    "version": "20.0.1.0.0",
    "category": "Supply Chain/Manufacturing",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["base_import", "mrp", "purchase_stock"],
    "data": [
        "security/ir.access.csv",
        "data/mps_cron.xml",
        "views/mrp_mps_views.xml",
        "views/mrp_mps_wizard_views.xml",
        "views/mrp_bom_views.xml",
        "views/product_views.xml",
        "views/res_config_settings_views.xml",
        "views/mrp_mps_menus.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "mrp_mps/static/src/scss/mrp_mps.scss",
            "mrp_mps/static/src/xml/mrp_mps_templates.xml",
            "mrp_mps/static/src/js/mrp_mps_search_model.js",
            "mrp_mps/static/src/js/mrp_mps_group_menu.js",
            "mrp_mps/static/src/js/mrp_mps_control_panel.js",
            "mrp_mps/static/src/js/mrp_mps_import_menu.js",
            "mrp_mps/static/src/js/mrp_mps_line.js",
            "mrp_mps/static/src/js/mrp_mps_model.js",
            "mrp_mps/static/src/js/mrp_mps_selection.js",
            "mrp_mps/static/src/js/mrp_mps_main.js",
        ],
        "web.assets_web_dark": [
            "mrp_mps/static/src/scss/mrp_mps.dark.scss",
        ],
    },
    "installable": True,
    "application": False,
    "auto_install": False,
}
