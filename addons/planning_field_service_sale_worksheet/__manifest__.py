# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Field Service Sale Worksheets",
    "summary": "Default worksheet template on plannable service products for interventions",
    "version": "20.0.1.0.0",
    "category": "Services/Field Service",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": [
        "planning_field_service_sale_timesheet",
        "planning_field_service_worksheet",
    ],
    "auto_install": True,
    "data": [
        "views/product_views.xml",
    ],
    "post_init_hook": "post_init",
    "installable": True,
    "application": False,
}
