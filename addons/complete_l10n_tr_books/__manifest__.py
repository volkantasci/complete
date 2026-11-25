# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    "name": "Türkiye - Legal Books",
    "summary": "Legal books of Türkiye: Yevmiye Defteri, Defter-i Kebir, Mizan",
    "version": "20.0.1.0.0",
    "category": "Accounting/Localizations",
    "license": "AGPL-3",
    "author": "Complete contributors",
    "website": "https://github.com/volkantasci/complete",
    "depends": ["l10n_tr", "account_fiscal_year", "account_financial_report", "report_xlsx"],
    "data": [
        "security/ir.access.csv",
        "views/book_wizard_views.xml",
        "views/account_move_views.xml",
        "report/reports.xml",
        "report/templates/books.xml",
    ],
    "post_init_hook": "post_init_hook",
    "installable": True,
    "application": False,
}
