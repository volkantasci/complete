# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    'name': 'Türkiye - Year-end Closing',
    'summary': 'Year-end entries of Türkiye: cost reflection, result, tax, closing, opening',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'license': 'AGPL-3',
    'author': 'Complete contributors',
    'website': 'https://github.com/volkantasci/complete',
    'depends': ['account_fiscal_year_closing', 'l10n_tr'],
    'data': [
        'security/ir.access.csv',
        'data/closing_template.xml',
        'views/reflection_rule_views.xml',
        'views/fiscalyear_closing_views.xml',
    ],
    'post_init_hook': 'tr_closing_post_init',
    'installable': True,
    'application': False,
}
