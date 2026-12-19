# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta  # pdis-bridge
from types import SimpleNamespace

from odoo import Command, fields  # pdis-bridge
from odoo.http import request_var
from odoo.tests import HttpCase, tagged  # pdis-bridge
from odoo.tests.common import JsonRpcException  # pdis-bridge
from odoo.tools import mute_logger  # pdis-bridge


@tagged('post_install', '-at_install')
class TestOrderTrackingDisplay(HttpCase):  # pdis-bridge
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company  # pdis-bridge
        cls.sale_journal = cls.env['account.journal'].create({  # pdis-bridge
            'name': 'OTD Sale Journal',  # pdis-bridge
            'type': 'sale',
            'code': 'OTDS',
            'company_id': cls.company.id,  # pdis-bridge
        })
        cls.cash_journal = cls.env['account.journal'].create({  # pdis-bridge
            'name': 'OTD Cash Journal',  # pdis-bridge
            'type': 'cash',
            'code': 'OTDC',
            'company_id': cls.company.id,  # pdis-bridge
        })
        cls.cash_method = cls.env['pos.payment.method'].create({  # pdis-bridge
            'name': 'OTD Cash',
            'journal_id': cls.cash_journal.id,  # pdis-bridge
            'type': 'cash',
            'company_id': cls.company.id,  # pdis-bridge
        })
        cls.pos_config = cls.env['pos.config'].create({  # pdis-bridge
            'name': 'OTD Counter',
            'company_id': cls.company.id,  # pdis-bridge
            'journal_id': cls.sale_journal.id,  # pdis-bridge
            'payment_method_ids': [Command.set(cls.cash_method.ids)],  # pdis-bridge
        })
        cls.product = cls.env['product.product'].create({  # pdis-bridge
            'name': 'OTD Wrap',
            'list_price': 8.0,
            'available_in_pos': True,
        })
        cls.three_stages = cls.env['pos.prep.stage']  # pdis-bridge
        for name in ('OTD Queue', 'OTD Almost', 'OTD Ready', 'OTD Done'):  # pdis-bridge
            cls.three_stages |= cls.env['pos.prep.stage'].create({'name': name})  # pdis-bridge
        cls.two_stage_b = cls.env['pos.prep.stage'].create({'name': 'OTD Waiting'})  # pdis-bridge
        cls.two_stage_a = cls.env['pos.prep.stage'].create({'name': 'OTD Handover'})  # pdis-bridge
        cls.two_stages = cls.two_stage_b | cls.two_stage_a  # pdis-bridge
        cls.display = cls.env['pos.prep.display'].create({  # pdis-bridge
            'name': 'OTD Main',
            'company_id': cls.company.id,  # pdis-bridge
            'pos_config_ids': [Command.set(cls.pos_config.ids)],  # pdis-bridge
            'stage_ids': [Command.set(cls.three_stages.ids)],  # pdis-bridge
        })
        cls.two_stage_display = cls.env['pos.prep.display'].create({  # pdis-bridge
            'name': 'OTD Two Stage',
            'company_id': cls.company.id,  # pdis-bridge
            'pos_config_ids': [Command.set(cls.pos_config.ids)],  # pdis-bridge
            'stage_ids': [Command.set(cls.two_stages.ids)],  # pdis-bridge
            'auto_clear': True,
            'clear_time_interval': 5,
        })
        if not cls.pos_config.current_session_id:  # pdis-bridge
            cls.pos_config.open_ui()
        cls.session = cls.pos_config.current_session_id  # pdis-bridge

    def _order_with_line(self, tracking='OTD-101', stage=None):  # pdis-bridge
        order = self.env['pos.order'].create({  # pdis-bridge
            'session_id': self.session.id,  # pdis-bridge
            'company_id': self.company.id,  # pdis-bridge
            'state': 'paid',
            'tracking_number': tracking,  # pdis-bridge
            'amount_total': 8.0,
            'amount_paid': 8.0,
            'amount_tax': 0.0,
            'amount_return': 0.0,
        })
        self.env['pos.order.line'].create({  # pdis-bridge
            'order_id': order.id,
            'product_id': self.product.id,  # pdis-bridge
            'qty': 1,
            'price_unit': self.product.list_price,  # pdis-bridge
            'price_subtotal': 8.0,
            'price_subtotal_incl': 8.0,  # pdis-bridge
        })
        prep_order = self.env['pos.prep.order'].create({'pos_order_id': order.id})  # pdis-bridge
        line = self.env['pos.prep.line'].create({  # pdis-bridge
            'prep_order_id': prep_order.id,  # pdis-bridge
            'product_id': self.product.id,  # pdis-bridge
            'quantity': 1,
            'stage_id': stage.id if stage else self.three_stages[0].id,  # pdis-bridge
            'last_stage_id': stage.id if stage else self.three_stages[0].id,  # pdis-bridge
            'todo': True,
            'last_stage_change': fields.Datetime.now(),  # pdis-bridge
        })
        return order, prep_order, line  # pdis-bridge

    def test_a20_public_routes_require_valid_token(self):  # pdis-bridge
        response = self.url_open('/pos-order-tracking/?access_token=bad-token')  # pdis-bridge
        self.assertEqual(response.status_code, 404)  # pdis-bridge
        response_missing = self.url_open('/pos-order-tracking/')  # pdis-bridge
        self.assertEqual(response_missing.status_code, 404)  # pdis-bridge
        url = f'/pos-order-tracking/?access_token={self.display.access_token}'  # pdis-bridge
        valid = self.url_open(url)  # pdis-bridge
        self.assertEqual(valid.status_code, 200)  # pdis-bridge
        with self.assertRaises(JsonRpcException), mute_logger('odoo.http'):  # pdis-bridge
            self.make_jsonrpc_request(  # pdis-bridge
                '/pos-order-tracking/get_orders', {'access_token': 'bad-token'}  # pdis-bridge
            )
        result = self.make_jsonrpc_request(  # pdis-bridge
            '/pos-order-tracking/get_orders',  # pdis-bridge
            {'id': self.display.id, 'access_token': self.display.access_token},  # pdis-bridge
        )
        self.assertIn('orders', result)  # pdis-bridge
        self.assertIn('done', result['orders'])  # pdis-bridge
        self.assertIn('notDone', result['orders'])  # pdis-bridge

    def test_a21_three_stage_ready_partition(self):  # pdis-bridge
        order, _prep, line = self._order_with_line('OTD-102', stage=self.three_stages[0])
        payload = self.display._get_pos_orders()  # pdis-bridge
        self.assertIn('OTD-102', payload['notDone'])  # pdis-bridge
        self.assertNotIn('OTD-102', payload['done'])  # pdis-bridge
        line.write({'stage_id': self.three_stages[2].id, 'last_stage_id': self.three_stages[1].id})
        payload = self.display._get_pos_orders()  # pdis-bridge
        self.assertIn('OTD-102', payload['done'])  # pdis-bridge
        self.assertNotIn('OTD-102', payload['notDone'])  # pdis-bridge
        self.assertIn('OTD-102', payload['ordersCompletedReadyDate'])  # pdis-bridge
        line.write({'stage_id': self.three_stages[3].id})  # pdis-bridge
        payload = self.display._get_pos_orders()  # pdis-bridge
        self.assertNotIn('OTD-102', payload['done'])  # pdis-bridge
        self.assertNotIn('OTD-102', payload['notDone'])  # pdis-bridge
        self.assertTrue(order)

    def test_a22_two_stage_ready_and_auto_clear(self):  # pdis-bridge
        _order, _prep, line = self._order_with_line('OTD-205', stage=self.two_stages[0])
        payload = self.two_stage_display._get_pos_orders()  # pdis-bridge
        self.assertNotIn('OTD-205', payload['done'])  # pdis-bridge
        line.write({'stage_id': self.two_stages[1].id})  # pdis-bridge
        payload = self.two_stage_display._get_pos_orders()  # pdis-bridge
        self.assertIn('OTD-205', payload['done'])  # pdis-bridge
        stale = fields.Datetime.now() - timedelta(minutes=20)  # pdis-bridge
        line.write({'last_stage_change': stale})  # pdis-bridge
        payload = self.two_stage_display._get_pos_orders()  # pdis-bridge
        self.assertNotIn('OTD-205', payload['done'])  # pdis-bridge
        self.two_stage_display.write({'auto_clear': False})  # pdis-bridge
        payload = self.two_stage_display._get_pos_orders()  # pdis-bridge
        self.assertIn('OTD-205', payload['done'])  # pdis-bridge

    def test_a23_bus_and_action_and_view_hook(self):  # pdis-bridge
        _order, _prep, line = self._order_with_line('OTD-310', stage=self.three_stages[0])
        line.change_state_status([{'id': line.id, 'todo': False}])  # pdis-bridge
        action = self.display.open_customer_display()  # pdis-bridge
        self.assertEqual(action['type'], 'ir.actions.act_url')  # pdis-bridge
        self.assertIn('/pos-order-tracking?access_token=', action['url'])  # pdis-bridge
        self.assertEqual(action['target'], 'new')  # pdis-bridge
        view = self.env.ref('pos_order_tracking_display.preparation_display_view_kanban_inherit')
        self.assertIn('open_customer_display', view.arch_db)  # pdis-bridge
        self.assertEqual(self.display._get_pos_orders()['done'], [])  # pdis-bridge
        token = request_var.set(SimpleNamespace(registry=self.env.registry))
        try:
            modules = self.env['ir.http']._get_translation_frontend_modules_name()  # pdis-bridge
        finally:
            request_var.reset(token)
        self.assertIn('pos_order_tracking_display', modules)  # pdis-bridge
        self.assertTrue(self.display._send_orders_to_customer_display())  # pdis-bridge
