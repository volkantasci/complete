# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    'name': 'Payroll Accounting',
    'version': '20.0.1.0.0',
    'summary': 'Post payslips to the salary journal, individually or as batch entries',
    'author': 'Complete contributors',
    'website': 'https://github.com/volkantasci/complete',
    'license': 'AGPL-3',
    'category': 'Human Resources/Payroll',  # payroll apps shelf
    'depends': [
        'hr_payroll',
        'accountant',
    ],
    'auto_install': True,
    'pre_init_hook': '_salaries_account_journal_pre_init',  # SLR journal cleanup
    'data': [
        'security/ir.access.csv',
        'data/hr_payroll_warning_data.xml',  # no-journal warning seed
        'views/hr_salary_rule_views.xml',  # rule accounting page
        'views/hr_payroll_structure_views.xml',  # salary journal field
        'views/hr_payslip_views.xml',
        'views/hr_payslip_run_views.xml',  # pay run entry buttons
        'views/res_config_settings_views.xml',
        'views/mock_account_move_wizard_views.xml',
    ],
    'installable': True,
    'application': False,
}
