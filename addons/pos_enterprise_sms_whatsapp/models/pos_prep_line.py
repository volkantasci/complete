# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class PosPrepLine(models.Model):  # pos-esw
    _inherit = 'pos.prep.line'

    def _notify_orders_ready(self, lines, before_ready):
        notified_orders = self.env['pos.order']
        for line in lines.exists():
            if not line.is_second_to_last_stage or before_ready.get(line.id):
                continue
            order = line.prep_order_id.pos_order_id
            if not order or order in notified_orders:
                continue
            displays = line.prep_display_ids or self.env['pos.prep.display'].search([])
            sent = False
            for display in displays:
                if display._should_notify_order(order, 'ready'):
                    display.send_order_notifications(order, 'ready')
                    sent = True
            if sent:
                notified_orders |= order
        return notified_orders

    def change_prep_line_stage(self, line_ids, direction=1, display_id=None):
        lines = line_ids if isinstance(line_ids, models.BaseModel) else self.browse(line_ids)
        before_ready = {line.id: bool(line.is_second_to_last_stage) for line in lines}
        res = super().change_prep_line_stage(line_ids, direction=direction, display_id=display_id)
        self._notify_orders_ready(lines, before_ready)
        return res

    def change_state_status(self, line_updates):
        ids = [entry.get('id') for entry in line_updates if entry.get('id')]
        lines = self.browse(ids)
        before_ready = {line.id: bool(line.is_second_to_last_stage) for line in lines}
        res = super().change_state_status(line_updates)
        self._notify_orders_ready(lines, before_ready)
        return res
