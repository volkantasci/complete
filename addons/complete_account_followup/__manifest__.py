# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    'name': 'Customer Follow-up',
    'summary': 'Partner follow-up totals, invoice reminders and TR balance confirmation on '
               'OCA credit control and Complete reports',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Accounting',
    'countries': ['tr'],
    'license': 'AGPL-3',
    'author': 'Complete contributors',
    'website': 'https://github.com/volkantasci/complete',
    'depends': ['account', 'mail', 'account_credit_control', 'account_reports'],
    'data': [
        'security/ir.access.csv',
        'data/ir_cron_data.xml',
        'data/mail_template_data.xml',
        'report/mutabakat_report.xml',
        'report/invoice_reminder_report.xml',
        'wizard/followup_reminder_views.xml',
        'views/res_partner_views.xml',
        'views/account_move_views.xml',
        'views/res_company_views.xml',
        'views/menus.xml',
    ],
    'installable': True,
    'application': False,
}
