# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    'name': 'Purchase Accountant',
    'summary': (
        'Purchase accrual entry point: accrual wizard from purchase order lines, '
        'Bills To Receive / Billed Not Received lists and purchase accrual settings'
    ),
    'version': '20.0.1.0.0',
    'category': 'Accounting/Accounting',
    'license': 'AGPL-3',
    'author': 'Complete contributors',
    'website': 'https://github.com/volkantasci/complete',
    'depends': ['purchase', 'account', 'account_reports'],
    'data': [
        'views/purchase_order_views.xml',
        'views/accrual_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'installable': True,
    'application': False,
}
