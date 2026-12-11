# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Appraisal - Skills",
    "version": "20.0.1.0.0",
    "category": "Human Resources/Appraisals",
    "summary": "Assess skills against target jobs, link goals, and report skill evolution",
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": ["hr_appraisal", "hr_skills"],
    "data": [
        "security/ir.access.csv",
        "data/appraisal_skills_templates.xml",
        "report/skill_evolution_report_views.xml",
        "views/appraisal_skills_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "hr_appraisal_skills/static/src/components/*.js",
            "hr_appraisal_skills/static/src/components/*.xml",
            "hr_appraisal_skills/static/src/components/*.scss",
        ],
    },
    "post_init_hook": "_populate_skills_for_confirmed",
    "installable": True,
    "auto_install": True,
    "application": False,
}
