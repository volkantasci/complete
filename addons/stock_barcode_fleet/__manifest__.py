# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Stock Barcode Fleet",
    "summary": "Print CMR consignment notes for outgoing transfers and batches in Barcode",
    "version": "20.0.1.0.0",
    "category": "Supply Chain/Inventory",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["stock_barcode", "stock_fleet"],
    "assets": {
        "web.assets_backend": [
            "stock_barcode_fleet/static/src/fleet_cmr_patch.js",
        ],
    },
    "installable": True,
    "auto_install": True,
    "application": False,
}
