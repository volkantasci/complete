# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class PosOrder(models.Model):
    _inherit = 'pos.order'

    avg_preparation_time = fields.Float(
        string='Average Preparation Time', compute='_compute_avg_times',
    )
    avg_service_time = fields.Float(
        string='Average Service Time', compute='_compute_avg_times',
    )

    @api.depends('lines.preparation_time', 'lines.service_time')
    def _compute_avg_times(self):
        for order in self:
            prep_times = [
                line.preparation_time for line in order.lines if line.preparation_time >= 0
            ]
            service_times = [
                line.service_time for line in order.lines if line.service_time >= 0
            ]
            order.avg_preparation_time = (
                sum(prep_times) / len(prep_times) if prep_times else -1
            )
            order.avg_service_time = (
                sum(service_times) / len(service_times) if service_times else -1
            )

    @api.model
    def _load_pos_preparation_data_fields(self):  # pdis
        parent = super()
        base = (
            parent._load_pos_preparation_data_fields()
            if hasattr(parent, '_load_pos_preparation_data_fields')
            else []
        )
        return list(base) + [
            'id', 'name', 'user_id', 'date_order', 'pos_reference',
            'tracking_number', 'floating_order_name', 'preset_id', 'preset_time',
            'internal_note', 'general_customer_note', 'uuid', 'config_id',
            'state', 'lines', 'prep_order_ids', 'internal_note',
        ]

    @api.model
    def _load_pos_preparation_data_domain(self, data):  # pdis
        parent = super()
        if hasattr(parent, '_load_pos_preparation_data_domain'):
            base = parent._load_pos_preparation_data_domain(data)
        else:
            base = []
        if base:
            return base
        return []

    @api.model
    def sync_from_ui(self, orders):
        result = super().sync_from_ui(orders)
        entries = result.get('pos.order', []) if isinstance(result, dict) else []
        ids = [entry.get('id') for entry in entries if entry.get('id')]
        if ids:
            created = self.browse(ids).exists()
            for order in created:
                if order.state == 'paid' and order._should_send_to_preparation():
                    order._send_order()
        return result

    def _notify_prep_display_on_order_delete(self):  # pdis
        displays = self.env['pos.prep.display'].sudo().search([])
        for display in displays:
            if display._should_receive_order_notification(self):
                display._send_bus_message('POS_ORDER_DELETED', {'pos_order_ids': self.ids})
        return True

    def unlink(self):
        orders = self.exists()
        if orders:
            orders._notify_prep_display_on_order_delete()
        return super().unlink()

    def action_pos_order_cancel(self):
        res = super().action_pos_order_cancel()
        orders = self.browse(self.env.context.get('active_ids'))
        prep_lines = orders.prep_order_ids.prep_line_ids
        if prep_lines:
            prep_lines.sudo().write({'cancelled': prep_lines.mapped('quantity')})
            displays = self.env['pos.prep.display'].sudo().search([])
            for display in displays:
                if display._should_receive_order_notification(orders):
                    display._send_load_orders_message()
        return res
