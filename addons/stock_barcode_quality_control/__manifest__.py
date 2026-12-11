# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Barcode Quality bridge module",
    "summary": "Launch and validate Quality Checks directly inside Barcode pickings and batches",
    "version": "20.0.1.0.0",
    "category": "Supply Chain/Inventory",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["stock_barcode", "quality_control"],
    "data": [
        "security/ir.access.csv",
    ],
    "assets": {
        "web.assets_backend": [
            "stock_barcode_quality_control/static/src/quality_barcode_patch.xml",
            "stock_barcode_quality_control/static/src/quality_barcode_patch.js",
        ],
    },
    "installable": True,
    "auto_install": True,
    "application": False,
}
