# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import logging

from odoo import fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class PosPrepDisplay(models.Model):  # pos-esw
    _inherit = 'pos.prep.display'

    sms_enabled = fields.Boolean(string='SMS Enabled', default=False)
    sms_order_received_id = fields.Many2one(
        'sms.template', string='Order received SMS template',
        domain=[('model', '=', 'pos.order')],
    )
    sms_order_ready_id = fields.Many2one(
        'sms.template', string='Order is ready SMS template',
        domain=[('model', '=', 'pos.order')],
    )
    whatsapp_enabled = fields.Boolean(string='WhatsApp Enabled', default=False)
    whatsapp_order_received_id = fields.Many2one(
        'whatsapp.template', string='Order received WhatsApp template',
        domain=[('model', '=', 'pos.order')],
    )
    whatsapp_order_ready_id = fields.Many2one(
        'whatsapp.template', string='Order is ready WhatsApp template',
        domain=[('model', '=', 'pos.order')],
    )
    notified_order_ids = fields.Many2many(
        'pos.order', 'pos_prep_display_notified_order_rel',
        string='Notified Orders', copy=False,
    )
    received_order_ids = fields.Many2many(
        'pos.order', 'pos_prep_display_received_order_rel',
        string='Received Notifications', copy=False,
    )

    def _should_notify_order(self, order, event):
        self.ensure_one()
        if not order or not order.partner_id:
            return False
        if not order._prep_order_phone():
            return False
        if event == 'received':
            if order in self.received_order_ids:
                return False
            return self.sms_enabled or self.whatsapp_enabled
        if event == 'ready':
            if order in self.notified_order_ids:
                return False
            return self.sms_enabled or self.whatsapp_enabled
        return False

    def _send_sms_for_order(self, order, template):
        if not template:
            return False
        phone = order._prep_order_phone()
        if not phone:
            return False
        try:
            composer = self.env['sms.composer'].with_context(
                active_id=order.id, active_model='pos.order'
            ).create({
                'composition_mode': 'comment',
                'res_model': 'pos.order',
                'res_id': order.id,
                'numbers': phone,
                'recipient_single_number_itf': phone,
                'template_id': template.id,
            })
            composer.action_send_sms()
        except UserError as error:
            _logger.warning('SMS notification skipped for order %s: %s', order.id, error)
            return False
        return True

    def _send_whatsapp_for_order(self, order, template):
        if not template:
            return False
        phone = order._prep_order_phone()
        if not phone:
            return False
        template_sudo = template.sudo()
        if template_sudo.model != 'pos.order':
            template_sudo = self.env['whatsapp.template'].sudo().search(
                [('model', '=', 'pos.order'), ('id', '=', template.id)], limit=1
            )
        if not template_sudo:
            return False
        if not template_sudo.wa_account_id:
            _logger.info(
                'WhatsApp notification skipped: template %s has no account', template_sudo.id
            )
            return False
        composer = self.env['whatsapp.composer'].sudo().with_context(
            wa_skip_template_guard=True,
            default_res_model='pos.order',
            default_res_ids=str([order.id]),
            default_phone=phone,
            default_wa_template_id=template_sudo.id,
        ).create({
            'res_model': 'pos.order',
            'res_ids': str([order.id]),
            'phone': phone,
            'wa_template_id': template_sudo.id,
        })
        composer._send_whatsapp_template(force_send_by_cron=False)
        return True

    def send_order_notifications(self, order, event):
        self.ensure_one()
        if not order or not order.partner_id:
            return False
        if event == 'ready' and order in self.notified_order_ids:
            return False
        if event == 'received' and order in self.received_order_ids:
            return False
        if self.sms_enabled:
            template = (
                self.sms_order_received_id if event == 'received' else self.sms_order_ready_id
            )
            self._send_sms_for_order(order, template)
        if self.whatsapp_enabled:
            template = (
                self.whatsapp_order_received_id
                if event == 'received'
                else self.whatsapp_order_ready_id
            )
            self._send_whatsapp_for_order(order, template)
        if event == 'ready':
            self.sudo().write({'notified_order_ids': [(4, order.id)]})
        elif event == 'received':
            self.sudo().write({'received_order_ids': [(4, order.id)]})
        return True
