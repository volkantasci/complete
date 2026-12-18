# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    'name': 'PoS Preparation Display Restaurant',  # pdis-bridge
    'summary': 'Kitchen Display bridge for restaurant tables, courses, split bills and firing',
    'version': '20.0.1.0.0',
    'category': 'Sales/Point of Sale',  # pdis-bridge
    'license': 'AGPL-3',
    'author': 'Complete contributors',  # pdis-bridge
    'website': 'https://github.com/volkantasci/complete',  # pdis-bridge
    'depends': ['pos_restaurant', 'pos_enterprise'],  # pdis-bridge
    'auto_install': True,
    'data': [
        'data/menu_activation.xml',  # pdis-bridge
    ],
    'post_init_hook': '_pos_restaurant_preparation_display_post_init',  # pdis-bridge
    'assets': {
        'pos_preparation_display.assets': [  # pdis-bridge
            'pos_restaurant_preparation_display/static/src/prep_display/restaurant_patch.js',
            'pos_restaurant_preparation_display/static/src/prep_display/restaurant_patch.xml',
            'pos_restaurant_preparation_display/static/src/prep_display/restaurant_patch.scss',
        ],
        'point_of_sale._assets_pos': [  # pdis-bridge
            'pos_restaurant_preparation_display/static/src/pos/restaurant_pos_patch.js',
        ],
    },
    'installable': True,
    'application': False,
}
