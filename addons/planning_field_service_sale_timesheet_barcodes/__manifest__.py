# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Field Service Barcodes",
    "summary": "Scan product and packaging barcodes inside the field service product catalog",
    "version": "20.0.1.0.0",
    "category": "Services/Field Service",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": [
        "planning_field_service_sale_timesheet",
        "barcodes",
    ],
    "auto_install": True,
    "data": [
        "security/ir.access.csv",
    ],
    "assets": {
        "web.assets_backend": [
            "planning_field_service_sale_timesheet_barcodes/static/src/fsm_catalog_barcode_patch.js",
            "planning_field_service_sale_timesheet_barcodes/static/src/fsm_catalog_barcode_patch.xml",
        ],
        "web.assets_unit_tests": [
            "planning_field_service_sale_timesheet_barcodes/static/tests/**/*.test.js",
        ],
    },
    "installable": True,
    "application": False,
}
