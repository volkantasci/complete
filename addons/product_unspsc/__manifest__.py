# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "UNSPSC Product Codes",
    "summary": "Public standard UNSPSC classification codes for products and units of measure",
    "version": "20.0.1.0.0",
    "category": "Accounting/Accounting",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["account"],
    "data": [
        "security/ir.access.csv",
        "views/product_unspsc_views.xml",
    ],
    "post_init_hook": "post_init_hook",
    "uninstall_hook": "uninstall_hook",
    "installable": True,
    "application": False,
}
