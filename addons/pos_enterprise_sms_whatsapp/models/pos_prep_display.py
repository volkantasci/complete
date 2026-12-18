# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import logging

from odoo import fields, models  # pdis-bridge
from odoo.exceptions import UserError  # pdis-bridge

_logger = logging.getLogger(__name__)  # pdis-bridge


class PosPrepDisplay(models.Model):  # pos-esw
    _inherit = 'pos.prep.display'  # pdis-bridge

    sms_enabled = fields.Boolean(string='SMS Enabled', default=False)  # pdis-bridge
    sms_order_received_id = fields.Many2one(  # pdis-bridge
        'sms.template', string='Order received SMS template',  # pdis-bridge
        domain=[('model', '=', 'pos.order')],  # pdis-bridge
    )
    sms_order_ready_id = fields.Many2one(  # pdis-bridge
        'sms.template', string='Order is ready SMS template',  # pdis-bridge
        domain=[('model', '=', 'pos.order')],  # pdis-bridge
    )
    whatsapp_enabled = fields.Boolean(string='WhatsApp Enabled', default=False)  # pdis-bridge
    whatsapp_order_received_id = fields.Many2one(  # pdis-bridge
        'whatsapp.template', string='Order received WhatsApp template',  # pdis-bridge
        domain=[('model', '=', 'pos.order')],  # pdis-bridge
    )
    whatsapp_order_ready_id = fields.Many2one(  # pdis-bridge
        'whatsapp.template', string='Order is ready WhatsApp template',  # pdis-bridge
        domain=[('model', '=', 'pos.order')],  # pdis-bridge
    )
    notified_order_ids = fields.Many2many(  # pdis-bridge
        'pos.order', 'pos_prep_display_notified_order_rel',  # pdis-bridge
        string='Notified Orders', copy=False,  # pdis-bridge
    )
    received_order_ids = fields.Many2many(  # pdis-bridge
        'pos.order', 'pos_prep_display_received_order_rel',  # pdis-bridge
        string='Received Notifications', copy=False,  # pdis-bridge
    )

    def _should_notify_order(self, order, event):  # pdis-bridge
        self.ensure_one()
        if not order or not order.partner_id:  # pdis-bridge
            return False
        if not order._prep_order_phone():  # pdis-bridge
            return False
        if event == 'received':
            if order in self.received_order_ids:  # pdis-bridge
                return False
            return self.sms_enabled or self.whatsapp_enabled  # pdis-bridge
        if event == 'ready':
            if order in self.notified_order_ids:  # pdis-bridge
                return False
            return self.sms_enabled or self.whatsapp_enabled  # pdis-bridge
        return False

    def _send_sms_for_order(self, order, template):  # pdis-bridge
        if not template:
            return False
        phone = order._prep_order_phone()  # pdis-bridge
        if not phone:
            return False
        try:
            composer = self.env['sms.composer'].with_context(  # pdis-bridge
                active_id=order.id, active_model='pos.order'  # pdis-bridge
            ).create({
                'composition_mode': 'comment',  # pdis-bridge
                'res_model': 'pos.order',
                'res_id': order.id,
                'numbers': phone,
                'recipient_single_number_itf': phone,  # pdis-bridge
                'template_id': template.id,  # pdis-bridge
            })
            composer.action_send_sms()  # pdis-bridge
        except UserError as error:  # pdis-bridge
            _logger.warning('SMS notification skipped for order %s: %s', order.id, error)
            return False
        return True

    def _send_whatsapp_for_order(self, order, template):  # pdis-bridge
        if not template:
            return False
        phone = order._prep_order_phone()  # pdis-bridge
        if not phone:
            return False
        template_sudo = template.sudo()  # pdis-bridge
        if template_sudo.model != 'pos.order':  # pdis-bridge
            template_sudo = self.env['whatsapp.template'].sudo().search(  # pdis-bridge
                [('model', '=', 'pos.order'), ('id', '=', template.id)], limit=1  # pdis-bridge
            )
        if not template_sudo:
            return False
        if not template_sudo.wa_account_id:  # pdis-bridge
            _logger.info(
                'WhatsApp notification skipped: template %s has no account', template_sudo.id
            )
            return False
        composer = self.env['whatsapp.composer'].sudo().with_context(  # pdis-bridge
            wa_skip_template_guard=True,  # pdis-bridge
            default_res_model='pos.order',  # pdis-bridge
            default_res_ids=str([order.id]),  # pdis-bridge
            default_phone=phone,
            default_wa_template_id=template_sudo.id,  # pdis-bridge
        ).create({
            'res_model': 'pos.order',
            'res_ids': str([order.id]),  # pdis-bridge
            'phone': phone,
            'wa_template_id': template_sudo.id,  # pdis-bridge
        })
        composer._send_whatsapp_template(force_send_by_cron=False)  # pdis-bridge
        return True

    def send_order_notifications(self, order, event):  # pdis-bridge
        self.ensure_one()
        if not order or not order.partner_id:  # pdis-bridge
            return False
        if event == 'ready' and order in self.notified_order_ids:  # pdis-bridge
            return False
        if event == 'received' and order in self.received_order_ids:  # pdis-bridge
            return False
        if self.sms_enabled:
            template = (
                self.sms_order_received_id if event == 'received' else self.sms_order_ready_id
            )
            self._send_sms_for_order(order, template)  # pdis-bridge
        if self.whatsapp_enabled:
            template = (
                self.whatsapp_order_received_id  # pdis-bridge
                if event == 'received'
                else self.whatsapp_order_ready_id  # pdis-bridge
            )
            self._send_whatsapp_for_order(order, template)  # pdis-bridge
        if event == 'ready':
            self.sudo().write({'notified_order_ids': [(4, order.id)]})  # pdis-bridge
        elif event == 'received':
            self.sudo().write({'received_order_ids': [(4, order.id)]})  # pdis-bridge
        return True
