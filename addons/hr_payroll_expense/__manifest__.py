# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    'name': 'Payroll Expense Reimbursement',
    'version': '20.0.1.0.0',
    'summary': 'Reimburse employee expenses through payslip input lines',
    'author': 'Complete contributors',
    'website': 'https://github.com/volkantasci/complete',
    'license': 'AGPL-3',
    'category': 'Human Resources/Payroll',  # payroll apps shelf
    'depends': [
        'hr_expense',
        'hr_payroll_account',
    ],
    'auto_install': True,
    'data': [
        'views/hr_expense_views.xml',
        'views/hr_payslip_views.xml',
        'views/product_template_views.xml',
        'views/account_payment_register_views.xml',  # duplicate payment alert
    ],
    'assets': {
        'web.assets_backend': [
            'hr_payroll_expense/static/src/js/hr_payroll_expense_list.js',
        ],
    },
    'installable': True,
    'application': False,
}
