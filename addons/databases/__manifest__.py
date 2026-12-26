# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Databases",
    "summary": (
        "Manage a self-hosted fleet of client databases on project records "
        "with XML-RPC and JSON-2 synchronization, KPI tracking and bulk user management"
    ),
    "version": "20.0.1.0.0",
    "category": "Services/Databases",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "icon": "/databases/static/description/icon.svg",
    "depends": [
        "project",
    ],
    "data": [
        "security/databases_security.xml",
        "security/ir.access.csv",
        "views/project_project_views.xml",
        "views/res_users_views.xml",
        "views/res_config_settings_views.xml",
        "views/databases_menus.xml",
        "wizard/databases_manage_users_views.xml",
        "wizard/databases_synchronization_views.xml",
        "wizard/project_template_create_wizard_views.xml",
        "data/ir_cron_data.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "databases/static/src/views/databases_project_list/databases_project_list_view.js",
            "databases/static/src/views/databases_form_controller.js",
            "databases/static/src/views/databases_templates.xml",
            "databases/static/src/scss/databases.scss",
        ],
        "web.assets_web_dark": [
            "databases/static/src/scss/databases.dark.scss",
        ],
        "web.assets_tests": [
            "databases/static/tests/tours/databases.js",
        ],
    },
    "application": True,
    "installable": True,
}
