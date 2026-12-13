# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "license": "AGPL-3",
    "author": "Complete contributors",
    "version": "20.0.1.0.0",
    "category": "Accounting/Accounting",
    "name": "Account Fiscal Report",
    "depends": ["account_reports"],
    "auto_install": True,
    "data": [
        "security/ir.access.csv",
        "data/fiscal_report.xml",
        "data/account_return_check_template.xml",
        "views/account_fiscal_category_views.xml",
        "views/account_account_views.xml",
    ],
    "installable": True,
    "application": False,
}