# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    'name': 'pos self prep display',
    'summary': 'Self-order bridge for Prep Display cancel guard, stand colours and alerts',
    'version': '20.0.1.0.0',
    'category': 'Sales/Point of Sale',
    'license': 'AGPL-3',
    'author': 'Complete contributors',
    'website': 'https://github.com/volkantasci/complete',
    'depends': ['pos_self_order', 'pos_enterprise'],
    'auto_install': True,
    'data': [],
    'assets': {
        'pos_preparation_display.assets': [
            'pos_self_order_preparation_display/static/src/prep_display/self_order_patch.js',
            'pos_self_order_preparation_display/static/src/prep_display/self_order_patch.xml',
            'pos_self_order_preparation_display/static/src/prep_display/self_order_patch.scss',
        ],
    },
    'installable': True,
    'application': False,
}
