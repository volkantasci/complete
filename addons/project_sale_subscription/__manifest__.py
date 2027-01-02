# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Project Subscriptions",
    "summary": "Link projects and analytic accounts to recurring subscriptions",
    "version": "20.0.1.0.0",
    "category": "Services/Project",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["project", "sale_subscription", "sale_project"],
    "auto_install": ["project", "sale_subscription"],
    "data": [
        "views/project_project_views.xml",
        "views/account_analytic_account_views.xml",
        "views/sale_order_views.xml",
    ],
    "installable": True,
    "application": False,
}