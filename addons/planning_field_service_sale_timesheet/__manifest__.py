# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Field Service Sales & Timesheets",
    "summary": "Bill field service time, materials, and travel fees on interventions",
    "version": "20.0.1.0.0",
    "category": "Services/Field Service",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": [
        "planning_field_service",
        "sale_planning",
        "sale_timesheet_enterprise",
    ],
    "auto_install": ["sale_planning", "planning_field_service"],
    "data": [
        "security/ir.access.csv",
        "data/planning_field_service_seed_data.xml",
        "views/product_views.xml",
        "views/planning_slot_views.xml",  # slot material views
        "views/sale_order_views.xml",
        "views/res_config_settings_views.xml",
        "views/planning_analysis_views.xml",
        "report/intervention_report_templates.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "planning_field_service_sale_timesheet/static/src/product_catalog/kanban_controller.js",
            "planning_field_service_sale_timesheet/static/src/product_catalog/kanban_controller.xml",
            "planning_field_service_sale_timesheet/static/src/fields/slot_sale_line_field.js",
        ],
    },
    "post_init_hook": "post_init",
    "uninstall_hook": "uninstall_hook",
    "installable": True,
    "application": False,
}
