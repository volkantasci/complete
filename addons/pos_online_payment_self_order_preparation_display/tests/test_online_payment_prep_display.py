# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestOnlinePaymentPrepDisplay(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.manager = cls.env['res.users'].create({
            'name': 'OPPD Manager',
            'login': 'oppd_manager',
            'group_ids': [Command.set([cls.env.ref('point_of_sale.group_pos_manager').id])],
        })
        cls.journal = cls.env['account.journal'].create({
            'name': 'OPPD Sale Journal',
            'type': 'sale',
            'code': 'OPPDS',
            'company_id': cls.company.id,
        })
        cls.cash_journal = cls.env['account.journal'].create({
            'name': 'OPPD Cash Journal',
            'type': 'cash',
            'code': 'OPPDC',
            'company_id': cls.company.id,
        })
        cls.cash_method = cls.env['pos.payment.method'].create({
            'name': 'OPPD Cash',
            'journal_id': cls.cash_journal.id,
            'type': 'cash',
            'company_id': cls.company.id,
        })
        cls.bank_journal = cls.env['account.journal'].create({
            'name': 'OPPD Bank Journal',
            'type': 'bank',
            'code': 'OPPDB',
            'company_id': cls.company.id,
        })
        cls.online_method = cls.env['pos.payment.method'].create({
            'name': 'OPPD Online',
            'journal_id': cls.bank_journal.id,
            'type': 'bank',
            'company_id': cls.company.id,
        })
        cls.pos_config = cls.env['pos.config'].create({
            'name': 'OPPD Mobile',
            'company_id': cls.company.id,
            'journal_id': cls.journal.id,
            'payment_method_ids': [Command.set((cls.cash_method | cls.online_method).ids)],
            'module_pos_restaurant': True,
            'self_ordering_mode': 'mobile',
            'self_ordering_default_user_id': cls.manager.id,
            'self_order_online_payment_method_id': cls.online_method.id,
            'self_ordering_pay_after': 'each',
        })
        cls.stage = cls.env['pos.prep.stage'].create({'name': 'OPPD Stage'})
        cls.display = cls.env['pos.prep.display'].create({
            'name': 'OPPD Display',
            'company_id': cls.company.id,
            'pos_config_ids': [Command.set(cls.pos_config.ids)],
            'stage_ids': [Command.set(cls.stage.ids)],
        })
        cls.product = cls.env['product.product'].create({
            'name': 'OPPD Taco',
            'list_price': 9.0,
            'available_in_pos': True,
        })
        if not cls.pos_config.current_session_id:
            cls.pos_config.open_ui()
        cls.session = cls.pos_config.current_session_id

    def _order(self, state='draft', source='mobile'):
        order = self.env['pos.order'].create({
            'session_id': self.session.id,
            'company_id': self.company.id,
            'state': state,
            'source': source,
            'use_self_order_online_payment': True,
            'amount_total': 9.0,
            'amount_paid': 9.0 if state != 'draft' else 0.0,
            'amount_tax': 0.0,
            'amount_return': 0.0,
        })
        self.env['pos.order.line'].create({
            'order_id': order.id,
            'product_id': self.product.id,
            'qty': 1,
            'price_unit': self.product.list_price,
            'price_subtotal': 9.0,
            'price_subtotal_incl': 9.0,
        })
        return order

    def test_a40_module_installed(self):
        module = self.env.ref('base.module_pos_online_payment_self_order_preparation_display')
        self.assertTrue(module.auto_install)
        self.assertEqual(module.state, 'installed')

    def test_a41_withheld_until_payment_confirmed(self):
        draft = self._order(state='draft', source='mobile')
        self.assertFalse(draft._should_send_to_preparation())
        draft._send_order()
        self.assertFalse(draft.prep_order_ids)
        paid = self._order(state='paid', source='mobile')
        self.assertTrue(paid._should_send_to_preparation())
        paidsource = self._order(state='paid', source='kiosk')
        self.assertTrue(paidsource._should_send_to_preparation())
        pos_order = self.env['pos.order'].create({
            'session_id': self.session.id,
            'company_id': self.company.id,
            'state': 'paid',
            'source': 'mobile',
            'amount_total': 9.0,
            'amount_paid': 9.0,
            'amount_tax': 0.0,
            'amount_return': 0.0,
        })
        self.assertTrue(pos_order._should_send_to_preparation())
