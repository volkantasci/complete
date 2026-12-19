# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Recruitment Reporting",
    "summary": (
        "Recruitment analytics reports: application analysis, source "
        "comparison, recruiter performance, and hiring velocity"
    ),
    "version": "20.0.1.0.0",
    "category": "Human Resources/" "Recruitment",
    "license": "AGPL-3",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "depends": ["hr_recruitment", "web_cohort"],
    "data": [
        "security/ir.access.csv",
        "views/hr_recruitment_stage_report_views.xml",
        "views/hr_recruitment_report_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "hr_recruitment_reports/static/src/components/ranking_panel/**/*",
        ],
        "web.assets_backend_lazy": [
            "hr_recruitment_reports/static/src/views/**/*",
        ],
    },
    "auto_install": True,
    "application": False,
    "installable": True,
}
