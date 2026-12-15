# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Field Service Reports",
    "summary": "Worksheet templates, photos, and reports for field service interventions",
    "version": "20.0.1.0.0",
    "category": "Services/Field Service",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["worksheet", "planning_field_service"],
    "auto_install": True,
    "data": [
        "security/ir.access.csv",
        "views/planning_analysis_views.xml",
        "views/worksheet_template_views.xml",  # worksheet templates action
        "views/planning_slot_views.xml",  # intervention form and search views
        "report/intervention_report_templates.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "planning_field_service_worksheet/static/src/components/photos_widget.js",
            "planning_field_service_worksheet/static/src/components/photos_widget.xml",
            "planning_field_service_worksheet/static/src/components/photos_widget.scss",
            "planning_field_service_worksheet/static/src/components/worksheet_properties_field.js",
            "planning_field_service_worksheet/static/src/fields/worksheet_template_many2one.js",
        ],
    },
    "post_init_hook": "post_init",
    "uninstall_hook": "uninstall_hook",
    "installable": True,
    "application": False,
}
