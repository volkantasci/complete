# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Accounting Reports - Cash Basis",
    "summary": "Dynamic cash-basis reporting via transaction-scoped prorated temp tables",
    "version": "20.0.1.0.0",
    "category": "Accounting/Accounting",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "license": "AGPL-3",
    "depends": ["account_reports"],
    "data": [
        "data/cash_basis_reports_data.xml",
        "views/account_report_views.xml",
    ],
    "installable": True,
    "auto_install": False,
    "application": False,
}
