# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Approvals - Purchase",
    "version": "20.0.1.0.0",
    "category": "Human Resources/Approvals",
    "summary": "Generate grouped draft Requests for Quotation from approved purchase requests",
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": ["approvals", "purchase"],
    "data": [
        "data/purchase_approval_data.xml",
        "views/purchase_approval_views.xml",
    ],
    "installable": True,
    "auto_install": True,
    "application": False,
}
