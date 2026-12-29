# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    'name': 'Analytic Budgets and Purchase Commitments',
    'summary': 'Analytic budgets with revision workflow, achieved actuals and purchase commitments',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Accounting',
    'license': 'AGPL-3',
    'author': 'Complete contributors',
    'website': 'https://github.com/volkantasci/complete',
    'depends': ['account', 'analytic', 'purchase', 'mail'],
    'data': [
        'security/ir.access.csv',
        'report/budget_report_views.xml',
        'views/account_budget_views.xml',
        'views/purchase_order_views.xml',
        'views/menus.xml',
    ],
    'installable': True,
    'application': False,
}