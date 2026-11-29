# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    'name': 'Türkiye - Cheques and Notes',
    'summary': 'Cheque and note portfolio of Türkiye: states, bordros, entries on the uniform '
               'chart',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'license': 'AGPL-3',
    'author': 'Complete contributors',
    'website': 'https://github.com/volkantasci/complete',
    'depends': ['account', 'mail', 'l10n_tr'],
    'data': [
        'security/ir.access.csv',
        'data/bordro_sequence.xml',
        'views/cheque_views.xml',
        'views/bordro_views.xml',
        'views/res_config_settings_views.xml',
        'views/menus.xml',
        'report/bordro_report.xml',
    ],
    'post_init_hook': 'tr_cheques_post_init',
    'installable': True,
    'application': False,
}
