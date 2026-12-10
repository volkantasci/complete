# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "eCommerce Subscription",
    "version": "20.0.1.0.0",
    "category": "Website/Website",
    "summary": "Online recurring plan selection, savings pills, and cart plan lock.",
    "description": (
        "Connects eCommerce with Subscriptions to display multi-plan radio tables, Buy Once "
        "versus recurring delivery controls, baseline savings percentages, single-plan cart "
        "validation, recurring donation options, portal website assignment, and backend columns."
    ),
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": ["website_sale", "sale_subscription"],
    "data": [
        "data/recurring_donation_data.xml",
        "views/sale_subscription_views.xml",
        "templates/subscription_product_templates.xml",
        "templates/subscription_cart_templates.xml",
    ],
    "assets": {
        "web.assets_frontend": [
            "website_sale_subscription/static/src/scss/subscription_storefront.scss",
            "website_sale_subscription/static/src/xml/subscription_pricing_table.xml",
            "website_sale_subscription/static/src/xml/donation_recurrence.xml",
            "website_sale_subscription/static/src/interactions/change_product_price.js",
            "website_sale_subscription/static/src/interactions/product_page_patch.js",
            "website_sale_subscription/static/src/interactions/add_to_cart_patch.js",
            "website_sale_subscription/static/src/interactions/donation_snippet_patch.js",
            "website_sale_subscription/static/src/js/cart_service_patch.js",
        ],
    },
    "installable": True,
    "application": False,
    "auto_install": True,
}
