# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "WMS Accounting Merge",
    "summary": (
        "Warn before merging products whose merge may affect inventory valuation"
    ),
    "description": (
        "Auto-installed bridge (data_cleaning, stock_account) that adds a confirmation "
        "warning on product and account merges that may affect inventory valuation."
    ),
    "version": "20.0.1.0.0",
    "category": "Productivity/Data Cleaning",
    "sequence": 139,
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["data_cleaning", "stock_account"],
    "auto_install": True,
    "installable": True,
    "application": False,
}
