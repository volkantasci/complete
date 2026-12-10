# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Quality features for Manufacturing",
    "version": "20.0.1.0.0",
    "category": "Manufacturing/Quality",
    "summary": "Connects manufacturing orders with quality control points, checks, and alerts.",
    "description": (
        "Generates manufacturing-level quality checks upon production order confirmation, "
        "blocks completion for standard operators when checks remain open, supports failure "
        "location routing, and displays quality buttons and alerts on production forms."
    ),
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": [
        "quality_control",
        "mrp",
    ],
    "data": [
        "security/quality_mrp.xml",
        "views/quality_mrp_views.xml",
        "report/quality_worksheet_report.xml",
    ],
    "installable": True,
    "auto_install": True,
    "application": False,
}
