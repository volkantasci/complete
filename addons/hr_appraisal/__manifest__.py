# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Appraisals",
    "summary": (
        "Manage employee performance appraisals, split feedback, goals, "
        "and automated review cycles"
    ),
    "version": "20.0.1.0.0",
    "category": "Human Resources/Appraisals",
    "sequence": 190,
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "icon": "/base/static/img/icons/hr_appraisal.png",
    "depends": [
        "calendar",
        "hr_gantt",
        "web_hierarchy",
    ],
    "data": [
        "security/hr_appraisal_security.xml",
        "security/ir.access.csv",
        "data/hr_appraisal_data.xml",
        "views/hr_appraisal_views.xml",
        "views/hr_appraisal_goal_views.xml",
        "views/hr_appraisal_config_views.xml",
        "views/hr_appraisal_wizard_views.xml",
        "views/hr_extensions_views.xml",
        "views/hr_appraisal_menus.xml",
    ],
    "demo": [
        "demo/hr_appraisal_demo.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "hr_appraisal/static/src/scss/appraisal.scss",
            "hr_appraisal/static/src/xml/appraisal_widgets.xml",
            "hr_appraisal/static/src/xml/appraisal_views.xml",
            "hr_appraisal/static/src/js/appraisal_widgets.js",
            "hr_appraisal/static/src/js/appraisal_views.js",
        ],
        "web.assets_web_dark": [
            "hr_appraisal/static/src/scss/appraisal.dark.scss",
        ],
    },
    "post_init_hook": "_seed_appraisal_scales",
    "installable": True,
    "application": True,
}
