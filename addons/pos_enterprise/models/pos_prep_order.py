# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import api, fields, models


class PosPrepOrder(models.Model):
    _inherit = 'pos.prep.order'

    completion_time = fields.Integer(string='Completion Time (minutes)', default=0)

    @api.model
    def _load_pos_preparation_data_fields(self, config=None):
        return ['id', 'pos_order_id', 'completion_time', 'uuid', 'prep_line_ids']

    @api.model
    def _clean_preparation_data(self):  # pdis
        limit = fields.Datetime.now() - timedelta(hours=24)
        old = self.sudo().search([('write_date', '<', limit)])
        if old:
            old.unlink()
        return True

    def _recompute_completion_time(self):
        """Recompute the completion time from the order's linked POS order lines.

        Only POS order lines linked to a preparation line with a POS order
        line are considered; negative durations count as zero. When no such
        link exists (all preparation lines cancelled) the value is kept.
        """
        for prep_order in self:
            pos_lines = prep_order.prep_line_ids.filtered('pos_order_line_id').mapped(
                'pos_order_line_id'
            )
            if not pos_lines:
                continue
            totals = [
                max(pos_line.preparation_time, 0) + max(pos_line.service_time, 0)
                for pos_line in pos_lines
            ]
            prep_order.sudo().write({'completion_time': int(max(totals) // 60)})
        return True

    @api.model
    def update_last_order_change(self, order):
        res = super().update_last_order_change(order)
        self._notify_pdis([order.id] if order else [])
        return res

    @api.model
    def _notify_pdis(self, pos_order_ids, sound=False):
        orders = (
            pos_order_ids
            if isinstance(pos_order_ids, models.BaseModel)
            else self.env['pos.order'].browse(pos_order_ids)
        )
        sent = self.env['pos.prep.display']
        for order in orders.exists():
            displays = self.env['pos.prep.display']._get_preparation_displays(order, [])
            for display in displays:
                display._send_load_orders_message(sound=sound)
            sent |= displays
        return sent
