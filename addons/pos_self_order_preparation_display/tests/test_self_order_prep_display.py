# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestSelfOrderPrepDisplay(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.manager = cls.env['res.users'].create({
            'name': 'SOPD Manager',
            'login': 'sopd_manager',
            'group_ids': [Command.set([cls.env.ref('point_of_sale.group_pos_manager').id])],
        })
        cls.journal = cls.env['account.journal'].create({
            'name': 'SOPD Sale Journal',
            'type': 'sale',
            'code': 'SOPDS',
            'company_id': cls.company.id,
        })
        cls.cash_journal = cls.env['account.journal'].create({
            'name': 'SOPD Cash Journal',
            'type': 'cash',
            'code': 'SOPDC',
            'company_id': cls.company.id,
        })
        cls.cash_method = cls.env['pos.payment.method'].create({
            'name': 'SOPD Cash',
            'journal_id': cls.cash_journal.id,
            'type': 'cash',
            'company_id': cls.company.id,
        })
        cls.pos_config = cls.env['pos.config'].create({
            'name': 'SOPD Kiosk',
            'company_id': cls.company.id,
            'journal_id': cls.journal.id,
            'payment_method_ids': [Command.set(cls.cash_method.ids)],
            'module_pos_restaurant': True,
            'self_ordering_mode': 'kiosk',
            'self_ordering_default_user_id': cls.manager.id,
        })
        cls.stage = cls.env['pos.prep.stage'].create({'name': 'SOPD New'})
        cls.display = cls.env['pos.prep.display'].create({
            'name': 'SOPD Display',
            'company_id': cls.company.id,
            'pos_config_ids': [Command.set(cls.pos_config.ids)],
            'stage_ids': [Command.set(cls.stage.ids)],
        })
        cls.product = cls.env['product.product'].create({
            'name': 'SOPD Burger',
            'list_price': 10.0,
            'available_in_pos': True,
        })
        if not cls.pos_config.current_session_id:
            cls.pos_config.open_ui()
        cls.session = cls.pos_config.current_session_id

    def _create_order(self, tracking='SOPD-77'):
        order = self.env['pos.order'].create({
            'session_id': self.session.id,
            'company_id': self.company.id,
            'state': 'draft',
            'tracking_number': tracking,
            'table_stand_number': '14',
            'amount_total': 10.0,
            'amount_paid': 0.0,
            'amount_tax': 0.0,
            'amount_return': 0.0,
        })
        self.env['pos.order.line'].create({
            'order_id': order.id,
            'product_id': self.product.id,
            'qty': 1,
            'price_unit': self.product.list_price,
            'price_subtotal': 10.0,
            'price_subtotal_incl': 10.0,
        })
        return order

    def test_a30_self_order_fields_and_paper_status(self):
        fields_list = self.env['pos.config']._load_pos_preparation_data_fields()
        self.assertIn('has_paper', fields_list)
        self.assertIn('name', fields_list)
        order_fields = self.env['pos.order']._load_pos_preparation_data_fields()
        self.assertIn('table_stand_number', order_fields)
        self.assertTrue(self.pos_config.has_paper)
        self.pos_config.write({'has_paper': False})
        self.display._paper_status_change(self.pos_config)
        self.assertFalse(self.pos_config.has_paper)
        self.display.change_paper_status(self.pos_config.id, True)
        self.pos_config.invalidate_recordset(['has_paper'])
        self.assertTrue(self.pos_config.has_paper)

    def test_a31_cancel_guard(self):
        order = self._create_order('SOPD-78')
        self.assertTrue(order.can_be_cancelled())
        prep_order = self.env['pos.prep.order'].create({'pos_order_id': order.id})
        line = self.env['pos.prep.line'].create({
            'prep_order_id': prep_order.id,
            'product_id': self.product.id,
            'quantity': 1,
            'stage_id': self.stage.id,
        })
        self.assertTrue(line)
        self.assertFalse(order.can_be_cancelled())
        from odoo.addons.pos_self_order_preparation_display.controllers.orders import (
            PosSelfOrderPreparationDisplayController,
        )
        self.assertTrue(hasattr(PosSelfOrderPreparationDisplayController, 'remove_order'))
        self.assertTrue(hasattr(PosSelfOrderPreparationDisplayController, 'change_printer_status'))
