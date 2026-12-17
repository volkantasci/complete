# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    'name': 'Master Production Schedule',  # mps-clean
    'summary': (
        'Period-based master production schedule workspace with multi-level '  # mps-clean
        'BoM demand propagation and replenishment'  # mps-clean
    ),
    'version': '20.0.1.0.0',
    'category': 'Supply Chain/Manufacturing',  # mps-clean
    'author': 'Complete contributors',  # mps-clean
    'website': 'https://github.com/volkantasci/complete',  # mps-clean
    'license': 'AGPL-3',
    'depends': ['base_import', 'mrp', 'purchase_stock'],  # mps-clean
    'data': [
        'security/ir.access.csv',
        'data/mps_cron.xml',
        'views/mrp_mps_views.xml',  # mps-clean
        'views/mrp_mps_wizard_views.xml',  # mps-clean
        'views/mrp_bom_views.xml',  # mps-clean
        'views/product_views.xml',  # mps-clean
        'views/res_config_settings_views.xml',  # mps-clean
        'views/mrp_mps_menus.xml',  # mps-clean
    ],
    'assets': {
        'web.assets_backend': [
            'mrp_mps/static/src/scss/mrp_mps.scss',  # mps-clean
            'mrp_mps/static/src/xml/mrp_mps_templates.xml',  # mps-clean
            'mrp_mps/static/src/js/mrp_mps_search_model.js',  # mps-clean
            'mrp_mps/static/src/js/mrp_mps_group_menu.js',  # mps-clean
            'mrp_mps/static/src/js/mrp_mps_control_panel.js',  # mps-clean
            'mrp_mps/static/src/js/mrp_mps_import_menu.js',  # mps-clean
            'mrp_mps/static/src/js/mrp_mps_line.js',  # mps-clean
            'mrp_mps/static/src/js/mrp_mps_model.js',  # mps-clean
            'mrp_mps/static/src/js/mrp_mps_selection.js',  # mps-clean
            'mrp_mps/static/src/js/mrp_mps_main.js',  # mps-clean
        ],
        'web.assets_web_dark': [
            'mrp_mps/static/src/scss/mrp_mps.dark.scss',  # mps-clean
        ],
    },
    'installable': True,
    'application': False,
    'auto_install': False,
}
