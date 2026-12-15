# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Field Service Sale Stock",
    "summary": (
        "Vehicle warehouses, lot tracking wizard, and automatic delivery validation "
        "for interventions"
    ),
    "version": "20.0.1.0.0",
    "category": "Services/Field Service",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": [
        "planning_field_service_sale_timesheet",
        "planning_field_service_stock",
        "sale_stock",
    ],
    "auto_install": True,
    "data": [
        "security/ir.access.csv",
        "views/planning_vehicle_warehouse_views.xml",
        "views/planning_slot_views.xml",  # slot material views
        "wizard/field_service_stock_tracking_views.xml",
        "views/stock_views.xml",
    ],
    "installable": True,
    "application": False,
}
