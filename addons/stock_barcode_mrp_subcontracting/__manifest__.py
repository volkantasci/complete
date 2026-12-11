# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Subcontract with Barcode",
    "summary": "Record subcontracting components and safeguard split receipts in Barcode",
    "version": "20.0.1.0.0",
    "category": "Supply Chain/Inventory",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["stock_barcode", "mrp_subcontracting"],
    "assets": {
        "web.assets_backend": [
            "stock_barcode_mrp_subcontracting/static/src/subcontract_line_patch.xml",
            "stock_barcode_mrp_subcontracting/static/src/subcontract_line_patch.js",
        ],
    },
    "installable": True,
    "auto_install": True,
    "application": False,
}
