# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import Command, fields
from odoo.tests import HttpCase, tagged
from odoo.tests.common import JsonRpcException
from odoo.tools import mute_logger


@tagged('post_install', '-at_install')
class TestOrderTrackingDisplay(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.sale_journal = cls.env['account.journal'].create({
            'name': 'OTD Sale Journal',
            'type': 'sale',
            'code': 'OTDS',
            'company_id': cls.company.id,
        })
        cls.cash_journal = cls.env['account.journal'].create({
            'name': 'OTD Cash Journal',
            'type': 'cash',
            'code': 'OTDC',
            'company_id': cls.company.id,
        })
        cls.cash_method = cls.env['pos.payment.method'].create({
            'name': 'OTD Cash',
            'journal_id': cls.cash_journal.id,
            'type': 'cash',
            'company_id': cls.company.id,
        })
        cls.pos_config = cls.env['pos.config'].create({
            'name': 'OTD Counter',
            'company_id': cls.company.id,
            'journal_id': cls.sale_journal.id,
            'payment_method_ids': [Command.set(cls.cash_method.ids)],
        })
        cls.product = cls.env['product.product'].create({
            'name': 'OTD Wrap',
            'list_price': 8.0,
            'available_in_pos': True,
        })
        cls.three_stages = cls.env['pos.prep.stage']
        for name in ('OTD Queue', 'OTD Almost', 'OTD Ready', 'OTD Done'):
            cls.three_stages |= cls.env['pos.prep.stage'].create({'name': name})
        cls.two_stage_b = cls.env['pos.prep.stage'].create({'name': 'OTD Waiting'})
        cls.two_stage_a = cls.env['pos.prep.stage'].create({'name': 'OTD Handover'})
        cls.two_stages = cls.two_stage_b | cls.two_stage_a
        cls.display = cls.env['pos.prep.display'].create({
            'name': 'OTD Main',
            'company_id': cls.company.id,
            'pos_config_ids': [Command.set(cls.pos_config.ids)],
            'stage_ids': [Command.set(cls.three_stages.ids)],
        })
        cls.two_stage_display = cls.env['pos.prep.display'].create({
            'name': 'OTD Two Stage',
            'company_id': cls.company.id,
            'pos_config_ids': [Command.set(cls.pos_config.ids)],
            'stage_ids': [Command.set(cls.two_stages.ids)],
            'auto_clear': True,
            'clear_time_interval': 5,
        })
        if not cls.pos_config.current_session_id:
            cls.pos_config.open_ui()
        cls.session = cls.pos_config.current_session_id

    def _order_with_line(self, tracking='OTD-101', stage=None):
        order = self.env['pos.order'].create({
            'session_id': self.session.id,
            'company_id': self.company.id,
            'state': 'paid',
            'tracking_number': tracking,
            'amount_total': 8.0,
            'amount_paid': 8.0,
            'amount_tax': 0.0,
            'amount_return': 0.0,
        })
        self.env['pos.order.line'].create({
            'order_id': order.id,
            'product_id': self.product.id,
            'qty': 1,
            'price_unit': self.product.list_price,
            'price_subtotal': 8.0,
            'price_subtotal_incl': 8.0,
        })
        prep_order = self.env['pos.prep.order'].create({'pos_order_id': order.id})
        line = self.env['pos.prep.line'].create({
            'prep_order_id': prep_order.id,
            'product_id': self.product.id,
            'quantity': 1,
            'stage_id': stage.id if stage else self.three_stages[0].id,
            'last_stage_id': stage.id if stage else self.three_stages[0].id,
            'todo': True,
            'last_stage_change': fields.Datetime.now(),
        })
        return order, prep_order, line

    def test_a20_public_routes_require_valid_token(self):
        response = self.url_open('/pos-order-tracking/?access_token=bad-token')
        self.assertEqual(response.status_code, 404)
        response_missing = self.url_open('/pos-order-tracking/')
        self.assertEqual(response_missing.status_code, 404)
        url = f'/pos-order-tracking/?access_token={self.display.access_token}'
        valid = self.url_open(url)
        self.assertEqual(valid.status_code, 200)
        with self.assertRaises(JsonRpcException), mute_logger('odoo.http'):
            self.make_jsonrpc_request('/pos-order-tracking/get_orders', {
                'params': {'access_token': 'bad-token'},
            })
        result = self.make_jsonrpc_request('/pos-order-tracking/get_orders', {
            'params': {'id': self.display.id, 'access_token': self.display.access_token},
        })
        self.assertIn('orders', result)
        self.assertIn('done', result['orders'])
        self.assertIn('notDone', result['orders'])

    def test_a21_three_stage_ready_partition(self):
        order, _prep, line = self._order_with_line('OTD-102', stage=self.three_stages[0])
        payload = self.display._get_pos_orders()
        self.assertIn('OTD-102', payload['notDone'])
        self.assertNotIn('OTD-102', payload['done'])
        line.write({'stage_id': self.three_stages[2].id, 'last_stage_id': self.three_stages[1].id})
        payload = self.display._get_pos_orders()
        self.assertIn('OTD-102', payload['done'])
        self.assertNotIn('OTD-102', payload['notDone'])
        self.assertIn('OTD-102', payload['ordersCompletedReadyDate'])
        line.write({'stage_id': self.three_stages[3].id})
        payload = self.display._get_pos_orders()
        self.assertNotIn('OTD-102', payload['done'])
        self.assertNotIn('OTD-102', payload['notDone'])
        self.assertTrue(order)

    def test_a22_two_stage_ready_and_auto_clear(self):
        _order, _prep, line = self._order_with_line('OTD-205', stage=self.two_stages[0])
        payload = self.two_stage_display._get_pos_orders()
        self.assertNotIn('OTD-205', payload['done'])
        line.write({'stage_id': self.two_stages[1].id})
        payload = self.two_stage_display._get_pos_orders()
        self.assertIn('OTD-205', payload['done'])
        stale = fields.Datetime.now() - timedelta(minutes=20)
        line.write({'last_stage_change': stale})
        payload = self.two_stage_display._get_pos_orders()
        self.assertNotIn('OTD-205', payload['done'])
        self.two_stage_display.write({'auto_clear': False})
        payload = self.two_stage_display._get_pos_orders()
        self.assertIn('OTD-205', payload['done'])

    def test_a23_bus_and_action_and_view_hook(self):
        _order, _prep, line = self._order_with_line('OTD-310', stage=self.three_stages[0])
        line.change_state_status([{'id': line.id, 'todo': False}])
        action = self.display.open_customer_display()
        self.assertEqual(action['type'], 'ir.actions.act_url')
        self.assertIn('/pos-order-tracking?access_token=', action['url'])
        self.assertEqual(action['target'], 'new')
        view = self.env.ref('pos_order_tracking_display.preparation_display_view_kanban_inherit')
        self.assertIn('open_customer_display', view.arch_db)
        self.assertEqual(self.display._get_pos_orders()['done'], [])
        modules = self.env['ir.http']._get_translation_frontend_modules_name()
        self.assertIn('pos_order_tracking_display', modules)
        self.assertTrue(self.display._send_orders_to_customer_display())
