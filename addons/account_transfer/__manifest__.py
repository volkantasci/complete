# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    'name': 'Account Transfers',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Accounting',
    'author': 'Complete contributors',
    'license': 'AGPL-3',
    'depends': ['account_accountant'],
    'data': [
        'security/ir.access.csv',
        'data/cron.xml',
        'views/account_move_views.xml',
        'views/transfer_model_views.xml',
    ],
    'installable': True,
    'application': False,
}