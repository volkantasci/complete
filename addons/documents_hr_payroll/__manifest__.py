# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Documents - Payroll",  # doc-pay
    "version": "20.0.1.0.0",
    "category": "Productivity/Documents",  # doc-pay
    "summary": "Private employee Payroll folders, payslip PDF archiving, and bulk payslip emailing",
    "author": "Complete contributors",  # doc-pay
    "license": "AGPL-3",
    "depends": ["documents_hr", "hr_payroll"],  # doc-pay
    "data": [
        "security/ir.access.csv",
        "data/hr_payroll_warning_data.xml",  # doc-pay
        "data/documents_hr_payroll_server_actions.xml",  # doc-pay
        "wizards/wizards_views.xml",  # doc-pay
        "views/res_config_settings_views.xml",  # doc-pay
        "views/documents_hr_payroll_views.xml",  # doc-pay
    ],
    "assets": {
        "web.assets_backend": [
            "documents_hr_payroll/static/src/**/*",  # doc-pay
        ],
    },
    "installable": True,
    "auto_install": True,
    "application": False,
    "post_init_hook": "_documents_hr_payroll_post_init",  # doc-pay
}
