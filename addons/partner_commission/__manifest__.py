# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Resellers Commissions For Subscription",
    "summary": "Reseller commission plans, referrer attribution, automatic POs, and reports.",
    "version": "20.0.1.0.0",
    "category": "Sales/Commissions",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": [
        "purchase",
        "partnership",
        "sale_subscription",
        "website_crm_partner_assign",
    ],
    "data": [
        "security/purchase_security.xml",
        "security/ir.access.csv",
        "data/data.xml",
        "views/commission_plan_views.xml",
        "views/account_move_views.xml",
        "views/purchase_order_views.xml",
        "views/res_config_settings_views.xml",
        "views/res_partner_grade_views.xml",
        "views/res_partner_views.xml",
        "views/sale_order_views.xml",
        "views/sale_subscription_views.xml",
        "views/report_views.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
}
