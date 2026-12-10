# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Documents - Accounting",
    "version": "20.0.1.0.0",
    "category": "Productivity/Documents",
    "summary": "Centralize journal files, create accounting entries, and export reports.",
    "license": "AGPL-3",
    "author": "Complete contributors",
    "depends": ["documents", "account_reports"],
    "data": [
        "security/ir.access.csv",
        "data/documents_account_data.xml",
        "views/folder_setting_views.xml",
        "views/res_config_settings_views.xml",
        "views/account_move_views.xml",
        "views/account_report_export_views.xml",
        "views/ir_actions_server_views.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": True,
    "post_init_hook": "_documents_account_post_init",
}
