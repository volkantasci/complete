# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Documents - HR",
    "version": "20.0.1.0.0",
    "category": "Productivity/Documents",
    "summary": "Provision private employee folders, access groups, and contract sync.",
    "license": "AGPL-3",
    "author": "Complete contributors",
    "depends": ["documents", "hr"],
    "data": [
        "data/documents_hr_data.xml",
        "views/hr_employee_views.xml",
        "views/res_config_settings_views.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": True,
    "post_init_hook": "_documents_hr_post_init",
}
