# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    'name': 'Türkiye - Currency Valuation',
    'summary': 'Valuation of foreign-currency balances at a period end (Kur Değerlemesi, VUK 280)',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'license': 'AGPL-3',
    'author': 'Complete contributors',
    'website': 'https://github.com/volkantasci/complete',
    'depends': ['complete_l10n_tr_rates', 'l10n_tr'],
    'data': [
        'security/ir.access.csv',
        'views/revaluation_views.xml',
    ],
    'installable': True,
    'application': False,
}
