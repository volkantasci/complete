# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Website Sales Dashboard",
    "summary": "eCommerce dashboard with online sales graph, pivot, and order filters",
    "version": "20.0.1.0.0",
    "category": "Website/Website",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["website_sale"],
    "auto_install": ["website_sale"],
    "application": False,
    "installable": True,
    "data": [
        "views/dashboard_view.xml",
    ],
}
