# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Approvals - Purchase - Stock",
    "version": "20.0.1.0.0",
    "category": "Human Resources/Approvals",
    "summary": "Route approval-generated RFQs to per-line warehouse receipt operations",
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": ["approvals_purchase", "purchase_stock"],
    "data": [
        "views/purchase_stock_approval_views.xml",
    ],
    "installable": True,
    "auto_install": True,
    "application": False,
}
