# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.tests.common import TransactionCase, tagged  # pdis-bridge


@tagged('post_install', '-at_install')
class TestOnlinePaymentPrepDisplay(TransactionCase):  # pdis-bridge
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company  # pdis-bridge
        cls.manager = cls.env['res.users'].create({  # pdis-bridge
            'name': 'OPPD Manager',
            'login': 'oppd_manager',
            'group_ids': [Command.set([cls.env.ref('point_of_sale.group_pos_manager').id])],
        })
        cls.journal = cls.env['account.journal'].create({  # pdis-bridge
            'name': 'OPPD Sale Journal',  # pdis-bridge
            'type': 'sale',
            'code': 'OPPDS',
            'company_id': cls.company.id,  # pdis-bridge
        })
        cls.cash_journal = cls.env['account.journal'].create({  # pdis-bridge
            'name': 'OPPD Cash Journal',  # pdis-bridge
            'type': 'cash',
            'code': 'OPPDC',
            'company_id': cls.company.id,  # pdis-bridge
        })
        cls.cash_method = cls.env['pos.payment.method'].create({  # pdis-bridge
            'name': 'OPPD Cash',
            'journal_id': cls.cash_journal.id,  # pdis-bridge
            'type': 'cash',
            'company_id': cls.company.id,  # pdis-bridge
        })
        cls.bank_journal = cls.env['account.journal'].create({  # pdis-bridge
            'name': 'OPPD Bank Journal',  # pdis-bridge
            'type': 'bank',
            'code': 'OPPDB',
            'company_id': cls.company.id,  # pdis-bridge
        })
        cls.online_method = cls.env['pos.payment.method'].create({  # pdis-bridge
            'name': 'OPPD Online',
            'journal_id': cls.bank_journal.id,  # pdis-bridge
            'type': 'bank',
            'company_id': cls.company.id,  # pdis-bridge
        })
        cls.pos_config = cls.env['pos.config'].create({  # pdis-bridge
            'name': 'OPPD Mobile',
            'company_id': cls.company.id,  # pdis-bridge
            'journal_id': cls.journal.id,  # pdis-bridge
            'payment_method_ids': [Command.set((cls.cash_method | cls.online_method).ids)],
            'module_pos_restaurant': True,  # pdis-bridge
            'self_ordering_mode': 'mobile',  # pdis-bridge
            'self_ordering_default_user_id': cls.manager.id,  # pdis-bridge
            'self_order_online_payment_method_id': cls.online_method.id,  # pdis-bridge
            'self_ordering_pay_after': 'each',  # pdis-bridge
        })
        cls.stage = cls.env['pos.prep.stage'].create({'name': 'OPPD Stage'})  # pdis-bridge
        cls.display = cls.env['pos.prep.display'].create({  # pdis-bridge
            'name': 'OPPD Display',
            'company_id': cls.company.id,  # pdis-bridge
            'pos_config_ids': [Command.set(cls.pos_config.ids)],  # pdis-bridge
            'stage_ids': [Command.set(cls.stage.ids)],  # pdis-bridge
        })
        cls.product = cls.env['product.product'].create({  # pdis-bridge
            'name': 'OPPD Taco',
            'list_price': 9.0,
            'available_in_pos': True,
        })
        if not cls.pos_config.current_session_id:  # pdis-bridge
            cls.pos_config.open_ui()
        cls.session = cls.pos_config.current_session_id  # pdis-bridge

    def _order(self, state='draft', source='mobile'):  # pdis-bridge
        order = self.env['pos.order'].create({  # pdis-bridge
            'session_id': self.session.id,  # pdis-bridge
            'company_id': self.company.id,  # pdis-bridge
            'state': state,
            'source': source,
            'use_self_order_online_payment': True,  # pdis-bridge
            'amount_total': 9.0,
            'amount_paid': 9.0 if state != 'draft' else 0.0,  # pdis-bridge
            'amount_tax': 0.0,
            'amount_return': 0.0,
        })
        self.env['pos.order.line'].create({  # pdis-bridge
            'order_id': order.id,
            'product_id': self.product.id,  # pdis-bridge
            'qty': 1,
            'price_unit': self.product.list_price,  # pdis-bridge
            'price_subtotal': 9.0,
            'price_subtotal_incl': 9.0,  # pdis-bridge
        })
        return order

    def test_a40_module_installed(self):  # pdis-bridge
        module = self.env.ref('base.module_pos_online_payment_self_order_preparation_display')
        self.assertTrue(module.auto_install)  # pdis-bridge
        self.assertEqual(module.state, 'installed')  # pdis-bridge

    def test_a41_withheld_until_payment_confirmed(self):  # pdis-bridge
        draft = self._order(state='draft', source='mobile')  # pdis-bridge
        self.assertFalse(draft._should_send_to_preparation())  # pdis-bridge
        draft._send_order()
        self.assertFalse(draft.prep_order_ids)  # pdis-bridge
        paid = self._order(state='paid', source='mobile')  # pdis-bridge
        self.assertTrue(paid._should_send_to_preparation())  # pdis-bridge
        paidsource = self._order(state='paid', source='kiosk')  # pdis-bridge
        self.assertTrue(paidsource._should_send_to_preparation())  # pdis-bridge
        pos_order = self.env['pos.order'].create({  # pdis-bridge
            'session_id': self.session.id,  # pdis-bridge
            'company_id': self.company.id,  # pdis-bridge
            'state': 'paid',
            'source': 'mobile',
            'amount_total': 9.0,
            'amount_paid': 9.0,
            'amount_tax': 0.0,
            'amount_return': 0.0,
        })
        self.assertTrue(pos_order._should_send_to_preparation())  # pdis-bridge
