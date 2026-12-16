# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Documents - Payroll",
    "version": "20.0.1.0.0",
    "category": "Productivity/Documents",
    "summary": "Private employee Payroll folders, payslip PDF archiving, and bulk payslip emailing",
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": ["documents_hr", "hr_payroll"],
    "data": [
        "security/ir.access.csv",
        "data/hr_payroll_warning_data.xml",
        "data/documents_hr_payroll_server_actions.xml",
        "wizards/wizards_views.xml",
        "views/res_config_settings_views.xml",
        "views/documents_hr_payroll_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "documents_hr_payroll/static/src/**/*",
        ],
    },
    "installable": True,
    "auto_install": True,
    "application": False,
    "post_init_hook": "_documents_hr_payroll_post_init",
}
