# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Multi-Company Consolidation",
    "version": "20.0.1.0.0",
    "category": "Accounting/Accounting",
    "summary": "Consolidated financial statements, horizontal groups, CTA, and intercompany bills",
    "author": "Complete contributors",
    "license": "AGPL-3",
    "depends": ["account", "mail", "account_accountant", "web_enterprise"],
    "data": [
        "security/ir.access.csv",
        "data/consolidation_reports_data.xml",
        "report/consolidation_pdf_report.xml",
        "views/horizontal_group_views.xml",
        "views/account_move_line_views.xml",
        "views/res_config_settings_views.xml",
        "views/consolidation_menus.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "complete_consolidation/static/src/scss/consolidation_report.scss",
            "complete_consolidation/static/src/components/consolidation_report.xml",
            "complete_consolidation/static/src/components/consolidation_report.js",
        ],
        "web.assets_web_dark": [
            "complete_consolidation/static/src/scss/consolidation_report.dark.scss",
        ],
    },
    "installable": True,
    "application": False,
}
