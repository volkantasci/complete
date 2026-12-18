# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models  # pdis-bridge


class PosOrder(models.Model):  # pos-esw
    _inherit = 'pos.order'

    @api.model
    def _wa_get_safe_phone_fields(self):  # pdis-bridge
        fields_list = super()._wa_get_safe_phone_fields()  # pdis-bridge
        for candidate in ('mobile', 'partner_id.phone', 'partner_id.mobile'):  # pdis-bridge
            if candidate not in fields_list:  # pdis-bridge
                fields_list.append(candidate)  # pdis-bridge
        return fields_list

    @api.model
    def _get_whatsapp_safe_fields(self):  # pdis-bridge
        safe = set(super()._get_whatsapp_safe_fields())  # pdis-bridge
        safe.update({
            'pos_reference',
            'preset_time',
            'tracking_number',
            'partner_id.name',
            'company_id.name',
        })
        return safe

    def _prep_order_phone(self):  # pdis-bridge
        self.ensure_one()
        if self.partner_id:
            partner_mob = getattr(self.partner_id, 'mobile', False)  # pdis-bridge
            return self.partner_id.phone or partner_mob or getattr(self, 'mobile', False) or False
        return getattr(self, 'mobile', False) or False  # pdis-bridge

    def _send_prep_order_notifications(self, prep_orders, event):  # pdis-bridge
        notified = self.env['pos.order']  # pdis-bridge
        for order in prep_orders.mapped('pos_order_id'):  # pdis-bridge
            if order in notified or not order.partner_id or not order._prep_order_phone():
                continue
            for display in self.env['pos.prep.display'].search([]):  # pdis-bridge
                if not display._should_notify_order(order, event):  # pdis-bridge
                    continue
                display.send_order_notifications(order, event)  # pdis-bridge
            notified |= order
        return notified

    def _find_new_prep_orders(self, created_orders, before):  # pdis-bridge
        created = self.env['pos.prep.order']  # pdis-bridge
        for order in created_orders:  # pdis-bridge
            known = before.get(order.id, set())  # pdis-bridge
            created |= order.prep_order_ids.filtered(lambda prep, ids=known: prep.id not in ids)
        return created

    def sync_from_ui(self, orders):  # pdis-bridge
        before = {}
        for entry in orders:
            uuid = entry.get('uuid')
            if not uuid:
                continue
            existing = self.search([('uuid', '=', uuid)], limit=1)  # pdis-bridge
            if existing:
                before[existing.id] = set(existing.prep_order_ids.ids)  # pdis-bridge
        result = super().sync_from_ui(orders)  # pdis-bridge
        ids = [entry.get('id') for entry in result.get('pos.order', []) if entry.get('id')]
        created = self._find_new_prep_orders(self.browse(ids).exists(), before)  # pdis-bridge
        if created:
            self._send_prep_order_notifications(created, 'received')  # pdis-bridge
        return result
