# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Purchase Quality",
    "version": "20.0.1.0.0",
    "category": "Supply Chain/Quality",
    "summary": "Displays supplier quality pass rates on Purchase Orders for Quality users",
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": [
        "quality_control",
        "purchase",
    ],
    "data": [
        "views/purchase_order_views.xml",
    ],
    "installable": True,
    "auto_install": True,
    "application": False,
}
