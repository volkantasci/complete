# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    'name': 'pos self prep display',  # pdis-bridge
    'summary': 'Self-order bridge for Prep Display cancel guard, stand colours and alerts',
    'version': '20.0.1.0.0',
    'category': 'Sales/Point of Sale',  # pdis-bridge
    'license': 'AGPL-3',
    'author': 'Complete contributors',  # pdis-bridge
    'website': 'https://github.com/volkantasci/complete',  # pdis-bridge
    'depends': ['pos_self_order', 'pos_enterprise'],  # pdis-bridge
    'auto_install': True,
    'data': [],
    'assets': {
        'pos_preparation_display.assets': [  # pdis-bridge
            'pos_self_order_preparation_display/static/src/prep_display/self_order_patch.js',
            'pos_self_order_preparation_display/static/src/prep_display/self_order_patch.xml',
            'pos_self_order_preparation_display/static/src/prep_display/self_order_patch.scss',
        ],
    },
    'installable': True,
    'application': False,
}
