# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    'name': 'Account Fiscal Report',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Accounting',
    'author': 'Complete contributors',
    'license': 'AGPL-3',
    'depends': ['account_reports'],
    'data': [
        'security/ir.access.csv',
        'data/fiscal_report.xml',
        'data/account_return_check_template.xml',
        'views/account_fiscal_category_views.xml',
        'views/account_account_views.xml',
    ],
    'auto_install': True,
    'installable': True,
    'application': False,
}