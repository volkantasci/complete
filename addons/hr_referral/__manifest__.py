# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Employee Referral",
    "summary": (
        "Employee referral dashboard, tracked sharing, rewards, alerts and "
        "referral analytics"
    ),
    "version": "20.0.1.0.0",
    "category": "Human Resources/" "Recruitment",
    "license": "AGPL-3",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "depends": [
        "hr_recruitment_reports",
        "website_hr_recruitment",
        "link_tracker",
        "hr_recruitment",
    ],
    "data": [
        "security/hr_referral_security.xml",
        "security/ir.access.csv",
        "data/hr_referral_data.xml",
        "data/hr_recruitment_stage_data.xml",
        "data/utm_data.xml",
        "data/mail_template_data.xml",
        "data/action_data.xml",
        "views/hr_referral_views.xml",
        "views/hr_referral_wizard_views.xml",
        "views/hr_referral_report_views.xml",
        "views/hr_referral_reward_report_views.xml",
        "views/hr_referral_applicant_views.xml",
        "views/hr_referral_job_views.xml",
        "views/hr_recruitment_stage_views.xml",
        "views/hr_referral_menus.xml",
        "views/hr_referral_website_templates.xml",
        "views/res_config_settings_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "hr_referral/static/src/js/**/*",
            "hr_referral/static/src/xml/**/*",
            "hr_referral/static/src/scss/hr_referral.scss",
        ],
        "web.assets_web_dark": [
            "hr_referral/static/src/scss/dark.scss",
        ],
        "web.assets_frontend": [
            "hr_referral/static/src/scss/website.scss",
        ],
        "web.assets_tests": [
            "hr_referral/static/tests/tours/**/*",
        ],
    },
    "uninstall_hook": "uninstall_hook",
    "application": True,
    "auto_install": False,
    "installable": True,
}
