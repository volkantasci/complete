# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    'name': 'PoS Order Tracking Customer Display',  # pdis-bridge
    'summary': 'Public customer-facing pickup readiness board linked from the Prep Display',
    'version': '20.0.1.0.0',
    'category': 'Sales/Point of Sale',  # pdis-bridge
    'license': 'AGPL-3',
    'author': 'Complete contributors',  # pdis-bridge
    'website': 'https://github.com/volkantasci/complete',  # pdis-bridge
    'depends': ['pos_enterprise', 'pos_self_order'],  # pdis-bridge
    'auto_install': True,
    'data': [
        'views/preparation_display_views.xml',  # pdis-bridge
        'views/order_tracking_templates.xml',  # pdis-bridge
    ],
    'assets': {
        'pos_order_tracking_display.assets': [  # pdis-bridge
            ('include', 'web._assets_helpers'),  # pdis-bridge
            ('include', 'web._assets_frontend_helpers'),  # pdis-bridge
            'web/static/src/scss/pre_variables.scss',  # pdis-bridge
            'web/static/lib/bootstrap/scss/_variables.scss',  # pdis-bridge
            'web/static/lib/bootstrap/scss/_variables-dark.scss',  # pdis-bridge
            'web/static/lib/bootstrap/scss/_maps.scss',  # pdis-bridge
            ('include', 'web._assets_bootstrap_frontend'),  # pdis-bridge
            ('include', 'web.icons_fonts'),  # pdis-bridge
            ('include', 'web._assets_core'),  # pdis-bridge
            'bus/static/src/*.js',
            'bus/static/src/services/**/*.js',  # pdis-bridge
            ('remove', 'bus/static/src/services/assets_watchdog_plugin.js'),  # pdis-bridge
            ('remove', 'bus/static/src/simple_notification_plugin.js'),  # pdis-bridge
            'bus/static/src/workers/*',  # pdis-bridge
            ('remove', 'bus/static/src/workers/bus_worker_script.js'),  # pdis-bridge
            'pos_order_tracking_display/static/src/order_tracking/order_tracking_display.js',
            'pos_order_tracking_display/static/src/order_tracking/order_tracking_display.xml',
            'pos_order_tracking_display/static/src/order_tracking/order_tracking_display.scss',
        ],
    },
    'installable': True,
    'application': False,
}
