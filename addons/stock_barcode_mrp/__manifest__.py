# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "MRP Barcode",
    "summary": "Process Manufacturing Orders, components, by-products, and kits in Barcode",
    "version": "20.0.1.0.0",
    "category": "Supply Chain/Inventory",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["stock_barcode", "mrp"],
    "data": [
        "security/ir.access.csv",
        "data/picking_type_defaults.xml",
        "views/mrp_barcode_views.xml",
        "views/stock_picking_type_views.xml",
        "views/res_config_settings_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "stock_barcode_mrp/static/src/scss/stock_barcode_mrp.scss",
            "stock_barcode_mrp/static/src/xml/change_production_qty_widget.xml",
            "stock_barcode_mrp/static/src/js/change_production_qty_widget.js",
            "stock_barcode_mrp/static/src/xml/mrp_header_component.xml",
            "stock_barcode_mrp/static/src/js/mrp_header_component.js",
            "stock_barcode_mrp/static/src/js/mrp_kanban_controller.js",
            "stock_barcode_mrp/static/src/xml/mrp_barcode_patch.xml",
            "stock_barcode_mrp/static/src/js/mrp_barcode_patch.js",
        ],
        "web.assets_web_dark": [
            "stock_barcode_mrp/static/src/scss/stock_barcode_mrp.dark.scss",
        ],
    },
    "uninstall_hook": "restore_barcode_operation_types",
    "installable": True,
    "auto_install": True,
    "application": False,
}
