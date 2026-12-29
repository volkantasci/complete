# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    'name': 'Point of Sale Enterprise',
    'summary': 'Preparation displays, prep stages, preparation time report and POS dark mode',
    'version': '20.0.1.0.0',
    'category': 'Sales/Point of Sale',
    'license': 'AGPL-3',
    'author': 'Complete contributors',
    'website': 'https://github.com/volkantasci/complete',
    'depends': ['web_enterprise', 'point_of_sale'],  # pdis
    'data': [
        'security/ir.access.csv',
        'data/prep_display_data.xml',
        'wizard/preparation_display_reset_wizard_views.xml',
        'views/preparation_display_views.xml',
        'views/pos_prep_stage_views.xml',
        'views/preparation_time_report_views.xml',
        'views/pos_order_views.xml',
        'views/pos_printer_views.xml',
        'views/prep_display_index.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'pos_enterprise/static/src/backend/duration_time_field.js',
            'pos_enterprise/static/src/backend/duration_time_field.xml',
        ],
        'point_of_sale._assets_pos': [
            'pos_enterprise/static/src/pos/pos_config_patch.js',
            'pos_enterprise/static/src/pos/prep_sync_context.js',
            'pos_enterprise/static/src/pos/pos_store_patch.js',
            'pos_enterprise/static/src/pos/burger_menu_patch.js',
            'pos_enterprise/static/src/pos/burger_menu_patch.xml',
        ],
        'pos_preparation_display.assets': [  # pdis
            ('include', 'point_of_sale.base_app'),
            ('include', 'web.icons_fonts'),
            'pos_enterprise/static/src/prep_display/**/*.js',
            'pos_enterprise/static/src/prep_display/**/*.xml',
            'pos_enterprise/static/src/prep_display/prep_display.scss',
        ],
        'web.assets_unit_tests': [
            'pos_enterprise/static/tests/**/*.test.js',
            'pos_enterprise/static/src/prep_display/prep_display_attributes.js',
            'pos_enterprise/static/src/pos/prep_sync_context.js',
        ],
        'pos_preparation_display.assets_dark': [  # pdis
            ('include', 'pos_preparation_display.assets'),  # pdis
            (
                'before',
                'web/static/src/scss/primary_variables.scss',
                'web_enterprise/static/src/theme/roles_light.scss',
            ),
            ('include', 'web.dark_mode_variables'),  # pdis
            'web_enterprise/static/src/**/*.dark.scss',  # pdis
            'pos_enterprise/static/src/prep_display/**/*.dark.scss',
        ],
        'point_of_sale.assets_pos_dark_styles': [  # pdis
            (
                'before',
                'web/static/src/scss/primary_variables.scss',
                'web_enterprise/static/src/theme/roles_light.scss',
            ),
            ('include', 'web.dark_mode_variables'),  # pdis
            'web_enterprise/static/src/**/*.dark.scss',  # pdis
            'pos_enterprise/static/src/pos/**/*.dark.scss',
        ],
        'point_of_sale.assets_prod_dark': [
            ('include', 'point_of_sale.assets_prod'),
            ('include', 'point_of_sale.assets_pos_dark_styles'),  # pdis
        ],
        'point_of_sale.customer_display_assets_dark': [
            ('include', 'point_of_sale.customer_display_assets'),
            ('include', 'point_of_sale.assets_pos_dark_styles'),  # pdis
        ],
    },
    'auto_install': True,
    'application': False,
    'installable': True,
}
