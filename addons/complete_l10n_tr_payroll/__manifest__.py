# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    'name': 'Complete Türkiye Payroll (Bordro & MUHSGK)',
    'version': '20.0.1.0.0',
    'summary': 'Türkiye statutory payroll engine (SGK, GVK, 7349, severance, MUHSGK bridge)',
    'author': 'Complete',
    'website': 'https://github.com/volkantasci/complete',
    'license': 'AGPL-3',
    'category': 'Human Resources/Payroll',  # payroll apps shelf
    'depends': [
        'hr_payroll',
        'hr_payroll_account',
        'complete_l10n_tr_declarations',
    ],
    'data': [
        'security/ir.access.csv',
        'data/tr_payroll_parameters.xml',
        'data/tr_payroll_structure.xml',
        'views/tr_payroll_views.xml',
    ],
    'installable': True,
    'application': False,
}
