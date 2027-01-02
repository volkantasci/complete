# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "eCommerce Rental Planning",
    "summary": "Link online rental orders to Planning shifts",
    "version": "20.0.1.0.0",
    "category": "Website/Website",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["website_sale_renting", "planning"],
    "auto_install": ["website_sale_renting", "planning"],
    "data": [
        "views/sale_order_views.xml",
        "views/planning_slot_views.xml",
    ],
    "installable": True,
    "application": False,
}
