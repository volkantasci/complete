# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Barcode",
    "summary": "Scan-first warehouse interface for transfers, packages, and physical inventory",
    "version": "20.0.2.0.0",
    "category": "Supply Chain",
    "sequence": 255,
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "icon": "/base/static/img/icons/stock_barcode.png",
    "depends": [
        "stock",
        "barcodes",
        "web",
        "web_enterprise",
    ],
    "data": [
        "security/stock_barcode_security.xml",
        "security/ir.access.csv",
        "views/cancel_operation_views.xml",
        "views/stock_barcode_views.xml",
        "views/res_config_settings_views.xml",
        "views/stock_picking_type_views.xml",
        "views/stock_picking_views.xml",
        "views/stock_location_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "stock_barcode/static/src/scss/stock_barcode.scss",
            "stock_barcode/static/src/scss/generate_lots_dialog.scss",
            "stock_barcode/static/src/js/barcode_sound.js",
            "stock_barcode/static/src/xml/main_menu.xml",
            "stock_barcode/static/src/js/main_menu.js",
            "stock_barcode/static/src/xml/barcode_kanban.xml",
            "stock_barcode/static/src/js/barcode_kanban.js",
            "stock_barcode/static/src/xml/barcode_client_action.xml",
            "stock_barcode/static/src/js/barcode_client_action.js",
        ],
        "web.assets_web_dark": [
            "stock_barcode/static/src/scss/stock_barcode.dark.scss",
        ],
    },
    "post_init_hook": "post_init_barcode_defaults",
    "installable": True,
    "application": True,
}
