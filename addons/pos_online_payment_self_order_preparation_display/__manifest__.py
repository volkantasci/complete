# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    'name': 'POS Self-Order / Online Payment / Preparation Display',  # pdis-bridge
    'summary': 'Withhold online-paid self-orders from Prep Display until paid',  # pdis-bridge
    'version': '20.0.1.0.0',
    'category': 'Sales/Point of Sale',  # pdis-bridge
    'license': 'AGPL-3',
    'author': 'Complete contributors',  # pdis-bridge
    'website': 'https://github.com/volkantasci/complete',  # pdis-bridge
    'depends': ['pos_enterprise', 'pos_online_payment_self_order'],  # pdis-bridge
    'auto_install': True,
    'data': [],
    'installable': True,
    'application': False,
}
