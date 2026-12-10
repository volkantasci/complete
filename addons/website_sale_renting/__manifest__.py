# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "eCommerce Rental",
    "version": "20.0.1.0.0",
    "category": "Website/Website",
    "summary": "Online rental period selection, catalog filtering, and cart scheduling.",
    "description": (
        "Bridges eCommerce with Rental to add per-website timezone configuration, optional "
        "shop date-range filtering, product date and hourly time pickers, single-period "
        "cart synchronization, checkout summaries, delivery-day lock, and a rental search snippet."
    ),
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": ["website_sale", "sale_renting"],
    "data": [
        "views/res_config_settings_views.xml",
        "views/sale_order_views.xml",
        "templates/rental_product_templates.xml",
        "templates/rental_shop_templates.xml",
        "templates/rental_cart_templates.xml",
        "templates/rental_snippets.xml",
    ],
    "assets": {
        "web.assets_frontend": [
            "website_sale_renting/static/src/scss/rental_storefront.scss",
            "website_sale_renting/static/src/js/rental_date_utils.js",
            "website_sale_renting/static/src/interactions/daterange_picker.js",
            "website_sale_renting/static/src/interactions/cart_summary.js",
            "website_sale_renting/static/src/interactions/rental_search_snippet.js",
            "website_sale_renting/static/src/interactions/product_page_patch.js",
            "website_sale_renting/static/src/interactions/shop_page_patch.js",
            "website_sale_renting/static/src/interactions/add_to_cart_patch.js",
        ],
        "website.website_builder_assets": [
            "website_sale_renting/static/src/website_builder/products_list_page_option_inherit.xml",
            "website_sale_renting/static/src/website_builder/rental_search_option.xml",
            "website_sale_renting/static/src/website_builder/rental_search_option_plugin.js",
        ],
    },
    "installable": True,
    "application": False,
    "auto_install": True,
}
