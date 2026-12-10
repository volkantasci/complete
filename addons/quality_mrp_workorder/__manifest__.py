# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Quality steps for Manufacturing Work Orders",
    "version": "20.0.1.0.0",
    "category": "Manufacturing/Quality",
    "summary": "Quality inspection steps, alerts, filters, and barcode commands for Shop Floor",
    "description": (
        "Separates work-order routing steps from order-level quality counts and lists, adds "
        "inline pass/fail and measurement handling with failure popups and PASS/FAIL barcode "
        "commands in Shop Floor, filters printable worksheet lots to the inspected product, "
        "and exposes work-order quality alerts."
    ),
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": [
        "quality_mrp",
        "mrp_workorder",
        "barcodes",
    ],
    "data": [
        "views/quality_mrp_workorder_views.xml",
        "report/quality_worksheet_report.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "quality_mrp_workorder/static/src/**/*",
        ],
    },
    "installable": True,
    "auto_install": True,
    "application": False,
}
