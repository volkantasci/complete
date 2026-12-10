# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Documents - Projects",
    "version": "20.0.1.0.0",
    "category": "Productivity/Documents",
    "summary": "Create synced project Documents workspaces with task routing and ACL sync.",
    "license": "AGPL-3",
    "author": "Complete contributors",
    "depends": ["documents", "project"],
    "data": [
        "data/documents_project_data.xml",
        "views/project_views.xml",
        "views/res_config_settings_views.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": True,
    "post_init_hook": "_documents_project_post_init",
}
