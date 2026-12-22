# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "website helpdesk sale",
    "summary": "Share generated helpdesk coupons through the eCommerce coupon share dialog",
    "version": "20.0.1.0.0",
    "category": "Services/Helpdesk",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["website_sale_loyalty", "helpdesk_sale_loyalty"],
    "auto_install": True,
    "application": False,
    "installable": True,
    "data": [
        "views/website_helpdesk_sale_loyalty_views.xml",
    ],
}
