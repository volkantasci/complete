# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    'name': 'Vendor Bill: Release to Pay',
    'version': '20.0.1.0.0',
    'category': 'Supply Chain/Purchase',
    'author': 'Complete contributors',
    'license': 'AGPL-3',
    'depends': ['purchase'],
    'data': [
        'views/account_invoice_view.xml',
        'views/account_journal_dashboard_view.xml',
        'views/res_config_settings_views.xml',
    ],
    'installable': True,
    'application': False,
}
