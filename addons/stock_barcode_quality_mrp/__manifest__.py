# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Barcode Quality MRP module",
    "summary": "Execute Manufacturing Order quality checks directly inside Barcode",
    "version": "20.0.1.0.0",
    "category": "Supply Chain/Inventory",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["stock_barcode_mrp", "quality_mrp"],
    "assets": {
        "web.assets_backend": [
            "stock_barcode_quality_mrp/static/src/mrp_quality_patch.js",
        ],
    },
    "installable": True,
    "auto_install": True,
    "application": False,
}
