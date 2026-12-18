# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
{
    'name': 'Point of Sale Settle Due',
    'summary': 'Settle customer invoices and deposit money from the Point of Sale',
    'version': '20.0.1.0.0',
    'category': 'Sales/Point of Sale',
    'license': 'AGPL-3',
    'author': 'Complete contributors',
    'website': 'https://github.com/volkantasci/complete',
    'depends': ['point_of_sale'],
    'auto_install': True,
    'application': False,
    'installable': True,
    'data': [
        'views/account_move_views.xml',
    ],
    'assets': {
        'point_of_sale._assets_pos': [
            'pos_settle_due/static/src/scss/settle_due.scss',
            'pos_settle_due/static/src/app/models/res_partner.js',
            'pos_settle_due/static/src/app/models/pos_order.js',
            'pos_settle_due/static/src/app/models/pos_payment.js',
            'pos_settle_due/static/src/app/services/pos_store.js',
            'pos_settle_due/static/src/app/screens/partner_list/partner_list.js',
            'pos_settle_due/static/src/app/screens/partner_list/partner_list.xml',
            'pos_settle_due/static/src/app/screens/partner_list/partner_line/partner_line.js',
            'pos_settle_due/static/src/app/screens/partner_list/partner_line/partner_line.xml',
            'pos_settle_due/static/src/app/screens/payment_screen/payment_screen.js',
            'pos_settle_due/static/src/app/screens/payment_screen/payment_screen.xml',
            'pos_settle_due/static/src/app/screens/payment_screen/payment_status/payment_status.js',
            'pos_settle_due/static/src/app/screens/product_screen/control_buttons/select_partner_button/select_partner_button.xml',
            'pos_settle_due/static/src/app/utils/order_payment_validation.js',
        ],
    },
}