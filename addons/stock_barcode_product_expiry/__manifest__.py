# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Barcode Expiry",
    "summary": "Display, capture, and decode GS1 expiration dates inside Barcode",
    "version": "20.0.1.0.0",
    "category": "Supply Chain/Inventory",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["stock_barcode", "product_expiry"],
    "data": [
        "security/ir.access.csv",
    ],
    "assets": {
        "web.assets_backend": [
            "stock_barcode_product_expiry/static/src/expiry_patch.xml",
            "stock_barcode_product_expiry/static/src/expiry_patch.js",
        ],
    },
    "installable": True,
    "auto_install": True,
    "application": False,
}
