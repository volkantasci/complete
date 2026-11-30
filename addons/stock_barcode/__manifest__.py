# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Barcode",
    "summary": "Warehouse barcode scanner for transfers, packaging, and inventory counts",
    "version": "20.0.1.0.0",
    "category": "Supply Chain",
    "sequence": 255,
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "icon": "/base/static/img/icons/stock_barcode.png",
    "depends": [
        "stock",
        "barcodes",
        "product_multi_barcode",
        "stock_move_location",
        "web",
    ],
    "data": [
        "security/ir.access.csv",
        "views/stock_barcode_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "stock_barcode/static/src/scss/stock_barcode.scss",
            "stock_barcode/static/src/xml/stock_barcode_app.xml",
            "stock_barcode/static/src/js/stock_barcode_app.js",
        ],
    },
    "installable": True,
    "application": True,
}
