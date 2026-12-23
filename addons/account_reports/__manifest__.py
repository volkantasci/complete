# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Accounting Reports",
    "summary": "Financial statements, ledgers, tax returns, audit working files, and exports",
    "version": "20.0.1.0.0",
    "category": "Accounting/Accounting",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["account_accountant", "analytic", "mail"],
    "data": [
        "security/ir.access.csv",
        "data/ir_access_override.xml",
        "data/reports_data.xml",
        "data/actions_data.xml",
        "data/ir_cron_data.xml",
        "data/mail_template_data.xml",
        "report/pdf_export_templates.xml",
        "views/account_report_views.xml",
        "views/account_return_views.xml",
        "views/wizard_views.xml",
        "views/menuitems.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "account_reports/static/src/scss/account_report.scss",
            "account_reports/static/src/scss/audit_kanban.scss",
            "account_reports/static/src/scss/account_pdf_export_template.scss",
            "account_reports/static/src/components/account_report_icons.xml",
            "account_reports/static/src/components/account_report_action.xml",
            "account_reports/static/src/components/account_report_action.js",
            "account_reports/static/src/components/accrual_list_controller.js",
            "account_reports/static/src/components/accrual_list_view.xml",
        ],
        "web.assets_web_dark": [
            "account_reports/static/src/scss/account_report.dark.scss",
        ],
    },
    "installable": True,
    "auto_install": True,
    "application": False,
}
