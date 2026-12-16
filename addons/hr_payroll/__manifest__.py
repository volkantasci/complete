# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    'name': 'Payroll',
    'summary': 'Payslips, pay runs, salary rules, and the payroll dashboard',  #
    'version': '20.0.1.0.0',
    'category': 'Human Resources/Payroll',  #
    'license': 'AGPL-3',
    'author': 'Complete contributors',  #
    'website': 'https://github.com/volkantasci/complete',  #
    'depends': ['mail', 'html_editor', 'hr_holidays_gantt'],  #
    'application': True,
    'installable': True,
    'data': [
        'security/hr_payroll_security.xml',  #
        'security/ir.access.csv',
        'data/hr_payroll_data.xml',
        'data/hr_payroll_structure_data.xml',  #
        'data/hr_salary_rule_data.xml',  #
        'data/hr_payroll_benefit_data.xml',  #
        'data/hr_payroll_warning_data.xml',  #
        'data/ir_cron_data.xml',
        'views/payslip_run_views.xml',  #
        'views/payslip_views.xml',
        'views/structure_views.xml',
        'views/salary_rule_views.xml',  #
        'views/attachment_views.xml',
        'views/headcount_views.xml',
        'views/warning_views.xml',
        'views/declaration_views.xml',  #
        'views/employee_views.xml',
        'views/reporting_views.xml',
        'views/wizard_views.xml',
        'views/payslip_input_views.xml',  #
        'views/settings_views.xml',
        'views/dashboard_action.xml',
        'views/menus.xml',
        'report/report_payslip.xml',
        'report/report_light_payslip.xml',  #
        'report/report_contribution_register.xml',  #
    ],
    'assets': {
        'web.assets_backend': [
            'hr_payroll/static/src/**/*.js',  #
            'hr_payroll/static/src/**/*.xml',  #
            'hr_payroll/static/src/**/*.scss',  #
            # lazy-loaded gantt bridge and dark-only rules have dedicated bundles  #
            ('remove', 'hr_payroll/static/src/gantt/**/*'),  #
            ('remove', 'hr_payroll/static/src/scss/hr_payroll.dark.scss'),  #
        ],
        'web.assets_backend_lazy': [
            'hr_payroll/static/src/gantt/**/*.js',  #
            'hr_payroll/static/src/gantt/**/*.xml',  #
        ],
        'web.assets_web_dark': [
            'hr_payroll/static/src/scss/hr_payroll.dark.scss',  #
        ],
        'web.assets_backend_lazy_dark': [  #
            'hr_payroll/static/src/scss/hr_payroll.dark.scss',  #
        ],
    },
    'post_init_hook': '_post_init_hook',  #
    'uninstall_hook': 'uninstall_hook',  #
}
