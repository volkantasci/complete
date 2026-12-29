# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    'name': 'Purchase Accountant',
    'summary': (
        'Purchase accrual entry point: accrual wizard from purchase order lines and '
        'accrual smart button on purchase orders'
    ),
    'version': '20.0.1.0.0',
    'category': 'Accounting/Accounting',
    'license': 'AGPL-3',
    'author': 'Complete contributors',
    'website': 'https://github.com/volkantasci/complete',
    'depends': ['purchase', 'account', 'account_reports'],
    'data': [
        'views/purchase_order_views.xml',
    ],
    'installable': True,
    'application': False,
}
