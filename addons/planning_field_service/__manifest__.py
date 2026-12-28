# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Field Service",
    "summary": "Plan, dispatch, execute, and report onsite customer interventions",
    "version": "20.0.1.0.0",
    "category": "Services/Field Service",
    "sequence": 135,
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": [
        "planning",
        "web_map",
        "base_geolocalize",
        "portal_rating",
        "mail",
        "portal",
    ],
    "data": [
        "security/ir.access.csv",
        "data/mail_templates.xml",
        "data/planning_field_service_data.xml",
        "report/intervention_report_templates.xml",
        "report/intervention_report_views.xml",
        "views/planning_slot_views.xml",  # slot form views
        "views/planning_field_service_views.xml",
        "views/planning_analysis_views.xml",
        "views/res_config_settings_views.xml",
        "views/portal_templates.xml",
    ],
    "assets": {
        "web.assets_frontend": [
            "planning_field_service/static/src/css/field_service_portal.css",
        ],
        "web.assets_backend": [
            "planning_field_service/static/src/scss/field_service.scss",
            "planning_field_service/static/src/views/fields/field_service_status_bar/field_service_status_bar.xml",
            "planning_field_service/static/src/views/fields/field_service_status_bar/field_service_status_bar.js",
            "planning_field_service/static/src/services/geolocation_service.js",
            "planning_field_service/static/src/views/patches/field_service_gantt.xml",
            "planning_field_service/static/src/views/patches/field_service_patches.js",
        ],
        "web.assets_backend_lazy": [
            "planning_field_service/static/src/views/map/field_service_map.xml",
            "planning_field_service/static/src/views/map/field_service_map.js",
        ],
        "web.assets_web_dark": [
            "planning_field_service/static/src/scss/field_service.dark.scss",
        ],
        "web.assets_backend_lazy_dark": [
            "planning_field_service/static/src/scss/field_service.dark.scss",
        ],
    },
    "post_init_hook": "post_init_hook",
    "uninstall_hook": "uninstall_hook",
    "installable": True,
    "application": True,
}
