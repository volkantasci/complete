# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from unittest.mock import patch  # pdis-bridge

from odoo import Command
from odoo.tests import HttpCase, tagged  # pdis-bridge


@tagged('post_install', '-at_install')
class TestSmsWhatsappNotifications(HttpCase):  # pdis-bridge
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company  # pdis-bridge
        cls.sale_journal = cls.env['account.journal'].create({  # pdis-bridge
            'name': 'ESW Sale Journal',  # pdis-bridge
            'type': 'sale',
            'code': 'ESWS',
            'company_id': cls.company.id,  # pdis-bridge
        })
        cls.cash_journal = cls.env['account.journal'].create({  # pdis-bridge
            'name': 'ESW Cash Journal',  # pdis-bridge
            'type': 'cash',
            'code': 'ESWC',
            'company_id': cls.company.id,  # pdis-bridge
        })
        cls.cash_method = cls.env['pos.payment.method'].create({  # pdis-bridge
            'name': 'ESW Cash',
            'journal_id': cls.cash_journal.id,  # pdis-bridge
            'type': 'cash',
            'company_id': cls.company.id,  # pdis-bridge
        })
        cls.pos_config = cls.env['pos.config'].create({  # pdis-bridge
            'name': 'ESW Counter',
            'company_id': cls.company.id,  # pdis-bridge
            'journal_id': cls.sale_journal.id,  # pdis-bridge
            'payment_method_ids': [Command.set(cls.cash_method.ids)],  # pdis-bridge
        })
        cls.product = cls.env['product.product'].create({  # pdis-bridge
            'name': 'ESW Panini',
            'list_price': 11.0,
            'available_in_pos': True,
        })
        cls.partner = cls.env['res.partner'].create({  # pdis-bridge
            'name': 'ESW Guest',
            'phone': '+905551112233',
        })
        cls.stage_a = cls.env['pos.prep.stage'].create({'name': 'ESW Prepare'})  # pdis-bridge
        cls.stage_b = cls.env['pos.prep.stage'].create({'name': 'ESW Ready'})  # pdis-bridge
        cls.stage_c = cls.env['pos.prep.stage'].create({'name': 'ESW Complete'})  # pdis-bridge
        templates = {
            'received': 'pos_enterprise_sms_whatsapp.sms_template_order_received_confirmation_pos',
            'ready': 'pos_enterprise_sms_whatsapp.sms_template_order_ready_pos',  # pdis-bridge
            'wa_received': 'pos_enterprise_sms_whatsapp.whatsapp_order_received_confirmation_pos',
            'wa_ready': 'pos_enterprise_sms_whatsapp.whatsapp_order_ready_confirmation_pos',
        }
        cls.templates = {key: cls.env.ref(xmlid) for key, xmlid in templates.items()}  # pdis-bridge
        cls.display = cls.env['pos.prep.display'].create({  # pdis-bridge
            'name': 'ESW Display',
            'company_id': cls.company.id,  # pdis-bridge
            'pos_config_ids': [Command.set(cls.pos_config.ids)],  # pdis-bridge
            'stage_ids': [Command.set((cls.stage_a | cls.stage_b | cls.stage_c).ids)],
            'sms_enabled': True,
            'sms_order_received_id': cls.templates['received'].id,  # pdis-bridge
            'sms_order_ready_id': cls.templates['ready'].id,  # pdis-bridge
            'whatsapp_enabled': True,
            'whatsapp_order_received_id': cls.templates['wa_received'].id,  # pdis-bridge
            'whatsapp_order_ready_id': cls.templates['wa_ready'].id,  # pdis-bridge
        })
        if not cls.pos_config.current_session_id:  # pdis-bridge
            cls.pos_config.open_ui()
        cls.session = cls.pos_config.current_session_id  # pdis-bridge

    def _order(self, partner=True, tracking='ESW-501'):  # pdis-bridge
        order = self.env['pos.order'].create({  # pdis-bridge
            'session_id': self.session.id,  # pdis-bridge
            'company_id': self.company.id,  # pdis-bridge
            'state': 'paid',
            'partner_id': self.partner.id if partner else False,  # pdis-bridge
            'tracking_number': tracking,  # pdis-bridge
            'amount_total': 11.0,
            'amount_paid': 11.0,
            'amount_tax': 0.0,
            'amount_return': 0.0,
        })
        self.env['pos.order.line'].create({  # pdis-bridge
            'order_id': order.id,
            'product_id': self.product.id,  # pdis-bridge
            'qty': 1,
            'price_unit': self.product.list_price,  # pdis-bridge
            'price_subtotal': 11.0,
            'price_subtotal_incl': 11.0,  # pdis-bridge
        })
        return order

    def _make_prep_order(self, order):  # pdis-bridge
        prep_order = self.env['pos.prep.order'].create({'pos_order_id': order.id})  # pdis-bridge
        line = self.env['pos.prep.line'].create({  # pdis-bridge
            'prep_order_id': prep_order.id,  # pdis-bridge
            'product_id': self.product.id,  # pdis-bridge
            'quantity': 1,
            'stage_id': self.stage_a.id,  # pdis-bridge
            'last_stage_id': self.stage_a.id,  # pdis-bridge
        })
        return prep_order, line

    def test_a50_fields_and_templates_seeded(self):  # pdis-bridge
        fields_map = self.env['pos.prep.display']._fields  # pdis-bridge
        for field in (
            'sms_enabled', 'sms_order_received_id', 'sms_order_ready_id',  # pdis-bridge
            'whatsapp_enabled', 'whatsapp_order_received_id', 'whatsapp_order_ready_id',
        ):
            self.assertIn(field, fields_map)  # pdis-bridge
        for key in ('received', 'ready', 'wa_received', 'wa_ready'):  # pdis-bridge
            self.assertEqual(self.templates[key].model, 'pos.order')  # pdis-bridge
        self.assertEqual(self.templates['wa_received'].template_type, 'utility')  # pdis-bridge
        self.assertIn('variable_ids', self.templates['wa_received']._fields)  # pdis-bridge
        view = self.env.ref('pos_enterprise_sms_whatsapp.view_pos_prep_display_form_inherit_comm')
        self.assertIn('Communication', view.arch_db)  # pdis-bridge

    def test_a51_received_and_ready_dispatch_once(self):  # pdis-bridge
        order = self._order(partner=True, tracking='ESW-502')  # pdis-bridge
        sms_calls = []
        wa_calls = []

        def fake_sms(display, order_rec, template):  # pdis-bridge
            sms_calls.append((order_rec.id, template.id if template else False))  # pdis-bridge
            return True

        def fake_wa(display, order_rec, template):  # pdis-bridge
            wa_calls.append((order_rec.id, template.id if template else False))  # pdis-bridge
            return True

        templates = self.templates  # pdis-bridge
        with patch.object(type(self.display), '_send_sms_for_order', fake_sms), patch.object(
            type(self.display), '_send_whatsapp_for_order', fake_wa  # pdis-bridge
        ):
            prep_order, line = self._make_prep_order(order)  # pdis-bridge
            self.env['pos.order']._send_prep_order_notifications(prep_order, 'received')
            self.env['pos.order']._send_prep_order_notifications(prep_order, 'received')
            line.change_prep_line_stage([line.id], direction=1)  # pdis-bridge
            received_sms = [c for c in sms_calls if c[1] == templates['received'].id]  # pdis-bridge
            ready_sms = [c for c in sms_calls if c[1] == templates['ready'].id]  # pdis-bridge
            received_wa = [c for c in wa_calls if c[1] == templates['wa_received'].id]
            ready_wa = [c for c in wa_calls if c[1] == templates['wa_ready'].id]  # pdis-bridge
            self.assertEqual(len(received_sms), 1)  # pdis-bridge
            self.assertEqual(len(ready_sms), 1)  # pdis-bridge
            self.assertEqual(len(received_wa), 1)  # pdis-bridge
            self.assertEqual(len(ready_wa), 1)  # pdis-bridge
        line.change_prep_line_stage([line.id], direction=1)  # pdis-bridge
        self.assertIn(order, self.display.notified_order_ids)  # pdis-bridge

    def test_a52_anonymous_order_skips_quietly(self):  # pdis-bridge
        order = self._order(partner=False, tracking='ESW-777')  # pdis-bridge
        self.assertFalse(order._prep_order_phone())  # pdis-bridge
        prep_order, _line = self._make_prep_order(order)  # pdis-bridge
        self.env['pos.order']._send_prep_order_notifications(prep_order, 'received')  # pdis-bridge
        self.assertFalse(self.display.notified_order_ids)  # pdis-bridge
        self.assertFalse(self.display.send_order_notifications(order, 'received'))  # pdis-bridge
        self.assertFalse(self.display._should_notify_order(order, 'ready'))  # pdis-bridge
