# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    'name': 'POS Enterprise SMS Whatsapp',
    'summary': 'Order received and order ready SMS and WhatsApp notifications from Prep Display',
    'version': '20.0.1.0.0',
    'category': 'Sales/Point of Sale',
    'license': 'AGPL-3',
    'author': 'Complete contributors',
    'website': 'https://github.com/volkantasci/complete',
    'depends': ['pos_restaurant', 'pos_self_order', 'pos_sms', 'whatsapp', 'pos_enterprise'],
    'auto_install': True,
    'data': [
        'data/notification_templates.xml',
        'views/preparation_display_views.xml',
    ],
    'installable': True,
    'application': False,
}
