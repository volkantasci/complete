# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.tests.common import TransactionCase, tagged  # pdis-bridge


@tagged('post_install', '-at_install')
class TestSelfOrderPrepDisplay(TransactionCase):  # pdis-bridge
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company  # pdis-bridge
        cls.manager = cls.env['res.users'].create({  # pdis-bridge
            'name': 'SOPD Manager',
            'login': 'sopd_manager',
            'group_ids': [Command.set([cls.env.ref('point_of_sale.group_pos_manager').id])],
        })
        cls.journal = cls.env['account.journal'].create({  # pdis-bridge
            'name': 'SOPD Sale Journal',  # pdis-bridge
            'type': 'sale',
            'code': 'SOPDS',
            'company_id': cls.company.id,  # pdis-bridge
        })
        cls.cash_journal = cls.env['account.journal'].create({  # pdis-bridge
            'name': 'SOPD Cash Journal',  # pdis-bridge
            'type': 'cash',
            'code': 'SOPDC',
            'company_id': cls.company.id,  # pdis-bridge
        })
        cls.cash_method = cls.env['pos.payment.method'].create({  # pdis-bridge
            'name': 'SOPD Cash',
            'journal_id': cls.cash_journal.id,  # pdis-bridge
            'type': 'cash',
            'company_id': cls.company.id,  # pdis-bridge
        })
        cls.pos_config = cls.env['pos.config'].create({  # pdis-bridge
            'name': 'SOPD Kiosk',
            'company_id': cls.company.id,  # pdis-bridge
            'journal_id': cls.journal.id,  # pdis-bridge
            'payment_method_ids': [Command.set(cls.cash_method.ids)],  # pdis-bridge
            'module_pos_restaurant': True,  # pdis-bridge
            'self_ordering_mode': 'kiosk',  # pdis-bridge
            'self_ordering_default_user_id': cls.manager.id,  # pdis-bridge
        })
        cls.stage = cls.env['pos.prep.stage'].create({'name': 'SOPD New'})  # pdis-bridge
        cls.display = cls.env['pos.prep.display'].create({  # pdis-bridge
            'name': 'SOPD Display',
            'company_id': cls.company.id,  # pdis-bridge
            'pos_config_ids': [Command.set(cls.pos_config.ids)],  # pdis-bridge
            'stage_ids': [Command.set(cls.stage.ids)],  # pdis-bridge
        })
        cls.product = cls.env['product.product'].create({  # pdis-bridge
            'name': 'SOPD Burger',
            'list_price': 10.0,
            'available_in_pos': True,
        })
        if not cls.pos_config.current_session_id:  # pdis-bridge
            cls.pos_config.open_ui()
        cls.session = cls.pos_config.current_session_id  # pdis-bridge

    def _create_order(self, tracking='SOPD-77'):  # pdis-bridge
        order = self.env['pos.order'].create({  # pdis-bridge
            'session_id': self.session.id,  # pdis-bridge
            'company_id': self.company.id,  # pdis-bridge
            'state': 'draft',
            'tracking_number': tracking,  # pdis-bridge
            'table_stand_number': '14',  # pdis-bridge
            'amount_total': 10.0,
            'amount_paid': 0.0,
            'amount_tax': 0.0,
            'amount_return': 0.0,
        })
        self.env['pos.order.line'].create({  # pdis-bridge
            'order_id': order.id,
            'product_id': self.product.id,  # pdis-bridge
            'qty': 1,
            'price_unit': self.product.list_price,  # pdis-bridge
            'price_subtotal': 10.0,
            'price_subtotal_incl': 10.0,  # pdis-bridge
        })
        return order

    def test_a30_self_order_fields_and_paper_status(self):  # pdis-bridge
        fields_list = self.env['pos.config']._load_pos_preparation_data_fields()  # pdis-bridge
        self.assertIn('has_paper', fields_list)  # pdis-bridge
        self.assertIn('name', fields_list)  # pdis-bridge
        order_fields = self.env['pos.order']._load_pos_preparation_data_fields()  # pdis-bridge
        self.assertIn('table_stand_number', order_fields)  # pdis-bridge
        self.assertTrue(self.pos_config.has_paper)  # pdis-bridge
        self.pos_config.write({'has_paper': False})  # pdis-bridge
        self.display._paper_status_change(self.pos_config)  # pdis-bridge
        self.assertFalse(self.pos_config.has_paper)  # pdis-bridge
        self.display.change_paper_status(self.pos_config.id, True)  # pdis-bridge
        self.pos_config.invalidate_recordset(['has_paper'])  # pdis-bridge
        self.assertTrue(self.pos_config.has_paper)  # pdis-bridge

    def test_a31_cancel_guard(self):  # pdis-bridge
        order = self._create_order('SOPD-78')  # pdis-bridge
        self.assertTrue(order.can_be_cancelled())  # pdis-bridge
        prep_order = self.env['pos.prep.order'].create({'pos_order_id': order.id})  # pdis-bridge
        line = self.env['pos.prep.line'].create({  # pdis-bridge
            'prep_order_id': prep_order.id,  # pdis-bridge
            'product_id': self.product.id,  # pdis-bridge
            'quantity': 1,
            'stage_id': self.stage.id,  # pdis-bridge
        })
        self.assertTrue(line)
        self.assertFalse(order.can_be_cancelled())  # pdis-bridge
        from odoo.addons.pos_self_order_preparation_display.controllers.orders import (
            PosSelfOrderPreparationDisplayController,  # pdis-bridge
        )
        self.assertTrue(hasattr(PosSelfOrderPreparationDisplayController, 'remove_order'))
        self.assertTrue(hasattr(PosSelfOrderPreparationDisplayController, 'change_printer_status'))
