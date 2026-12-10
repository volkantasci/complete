# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Documents - Recruitment",
    "version": "20.0.1.0.0",
    "category": "Productivity/Documents",
    "summary": "Centralize recruitment files, sync reviewer access, and create applicants.",
    "license": "AGPL-3",
    "author": "Complete contributors",
    "depends": ["documents_hr", "hr_recruitment"],
    "data": [
        "data/documents_hr_recruitment_data.xml",
        "views/hr_recruitment_views.xml",
        "views/res_config_settings_views.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": True,
    "post_init_hook": "_documents_hr_recruitment_post_init",
}
