# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    'name': 'Türkiye - Financial Statements',
    'summary': 'Detailed balance sheet and income statement of Türkiye (MSUGT) on MIS Builder',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations/Reporting',
    'countries': ['tr'],
    'license': 'AGPL-3',
    'author': 'Complete contributors',
    'website': 'https://github.com/volkantasci/complete',
    'depends': ['l10n_tr', 'mis_builder'],
    'data': [
        'security/ir.access.csv',
        'data/mis_report_tr_statements.xml',
        'views/statement_run_views.xml',
    ],
    'installable': True,
    'application': False,
}
