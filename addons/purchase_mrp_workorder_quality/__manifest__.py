# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Full Traceability Report Demo Data",
    "version": "20.0.1.0.0",
    "category": "Supply Chain/Manufacturing",
    "summary": "Optional traceability bridge fixtures for purchase, manufacturing, and quality",
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": [
        "purchase_stock",
        "quality_mrp_workorder",
        "purchase_mrp",
    ],
    "demo": [
        "data/purchase_mrp_workorder_quality_demo.xml",
    ],
    "installable": True,
    "auto_install": True,
    "application": False,
}
