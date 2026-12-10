# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Documents - Approvals",
    "version": "20.0.1.0.0",
    "category": "Productivity/Documents",
    "summary": "Centralize approval request attachments in Documents with private access.",
    "license": "AGPL-3",
    "author": "Complete contributors",
    "depends": ["documents", "approvals"],
    "data": [
        "data/documents_approvals_data.xml",
        "views/approval_request_views.xml",
        "views/res_config_settings_views.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": True,
    "post_init_hook": "_documents_approval_post_init",
}
