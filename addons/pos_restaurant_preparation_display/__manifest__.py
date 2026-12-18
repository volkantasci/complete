# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    'name': 'PoS Preparation Display Restaurant',
    'summary': 'Kitchen Display bridge for restaurant tables, courses, split bills and firing',
    'version': '20.0.1.0.0',
    'category': 'Sales/Point of Sale',
    'license': 'AGPL-3',
    'author': 'Complete contributors',
    'website': 'https://github.com/volkantasci/complete',
    'depends': ['pos_restaurant', 'pos_enterprise'],
    'auto_install': True,
    'data': [
        'data/menu_activation.xml',
    ],
    'post_init_hook': '_pos_restaurant_preparation_display_post_init',
    'assets': {
        'pos_preparation_display.assets': [
            'pos_restaurant_preparation_display/static/src/prep_display/restaurant_patch.js',
            'pos_restaurant_preparation_display/static/src/prep_display/restaurant_patch.xml',
            'pos_restaurant_preparation_display/static/src/prep_display/restaurant_patch.scss',
        ],
        'point_of_sale._assets_pos': [
            'pos_restaurant_preparation_display/static/src/pos/restaurant_pos_patch.js',
        ],
    },
    'installable': True,
    'application': False,
}
