# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Subscriptions",
    "summary": "Recurring contracts, automatic invoicing, MRR analytics, and renewals",
    "version": "20.0.1.0.0",
    "category": "Sales/Sales",
    "sequence": 40,
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "icon": "/base/static/img/icons/sale_subscription.png",
    "depends": [
        "sale_management",
        "account",
        "portal",
        "rating",
        "web_cohort",
    ],
    "data": [
        "security/ir.access.csv",
        "data/sale_subscription_data.xml",
        "wizard/sale_subscription_close_reason_wizard_views.xml",
        "wizard/sale_subscription_change_customer_wizard_views.xml",
        "views/sale_subscription_plan_views.xml",
        "views/sale_order_close_reason_views.xml",
        "views/sale_order_log_views.xml",
        "views/sale_subscription_views.xml",
        "views/product_views.xml",
        "views/sale_order_template_views.xml",
        "views/sale_subscription_report_views.xml",
        "views/res_config_settings_views.xml",
        "views/sale_subscription_portal_templates.xml",
        "views/sale_subscription_menus.xml",
    ],
    "demo": [
        "demo/sale_subscription_demo.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "sale_subscription/static/src/scss/sale_subscription.scss",
            "sale_subscription/static/src/js/subscription_line_patch.js",
        ],
    },
    "installable": True,
    "application": True,
}
