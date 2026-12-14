# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Sale Planning",
    "summary": "Plan the services sold on sales orders as workforce shifts",
    "version": "20.0.1.0.0",
    "category": "Sales/Sales",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["sale_management", "sale_service", "planning"],
    "auto_install": ["sale_management", "planning"],
    "data": [
        "security/ir.access.csv",
        "data/planning_role_data.xml",
        "views/product_views.xml",
        "views/sale_order_views.xml",
        "views/res_partner_views.xml",
        "views/planning_role_views.xml",
        "views/planning_slot_views.xml",
        "views/planning_analysis_views.xml",
    ],
    "uninstall_hook": "uninstall_hook",
    "installable": True,
    "application": False,
}