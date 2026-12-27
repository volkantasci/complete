# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    'name': 'SEPA Payments for Payroll',
    'version': '20.0.1.0.0',
    'summary': 'Build SEPA ISO 20022 pain.001 wage payment files for pay runs',
    'author': 'Complete contributors',
    'website': 'https://github.com/volkantasci/complete',
    'license': 'AGPL-3',
    'category': 'Human Resources/Payroll',  # payroll apps shelf
    'depends': [
        'hr_payroll',
        'hr_payroll_account',
        'account_iso20022',
    ],
    'data': [
        'data/hr_payroll_warning_data.xml',  # IBAN country warning
        'views/hr_payrun_views.xml',
    ],
    'installable': True,
    'application': False,
    'uninstall_hook': '_hr_payroll_account_iso20022_uninstall_hook',  # reset SEPA formats
}
