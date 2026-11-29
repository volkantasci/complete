# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    'name': 'Türkiye - TCMB Exchange Rates',
    'summary': 'Indicative exchange rates of the Central Bank of the Republic of Türkiye (TCMB)',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Localizations',
    'license': 'AGPL-3',
    'author': 'Complete contributors',
    'website': 'https://github.com/volkantasci/complete',
    'depends': ['currency_rate_update', 'account'],
    'data': [
        'security/ir.access.csv',
        'views/tcmb_bulletin_views.xml',
        'views/res_currency_rate_provider_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'installable': True,
    'application': False,
}
