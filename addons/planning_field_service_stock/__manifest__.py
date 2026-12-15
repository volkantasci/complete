# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Field Service Stock",
    "summary": "Track customer equipment by serial or lot number on field service interventions",
    "version": "20.0.1.0.0",
    "category": "Services/Field Service",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["planning_field_service", "stock"],
    "auto_install": True,
    "data": [
        "security/ir.access.csv",
        "views/planning_slot_views.xml",
        "views/stock_lot_views.xml",
        "report/intervention_report_templates.xml",
    ],
    "post_init_hook": "post_init",
    "installable": True,
    "application": False,
}
