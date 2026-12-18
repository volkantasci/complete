# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class PosPrepDisplay(models.Model):  # pos-otd
    _inherit = 'pos.prep.display'

    def _ordered_stages(self):
        self.ensure_one()
        return self.stage_ids.sorted(key=lambda stage: (stage.sequence, stage.id))

    def _order_tracking_label(self, pos_order):
        return pos_order.tracking_number or pos_order.pos_reference or pos_order.name or ''

    def _get_pos_orders(self):
        self.ensure_one()
        stages = self._ordered_stages()
        empty = {'done': [], 'notDone': [], 'ordersCompletedReadyDate': {}}
        if len(stages) <= 1:
            return empty
        ready_stage = stages[-2] if len(stages) >= 3 else stages[-1]
        final_stage = stages[-1] if len(stages) >= 3 else False
        lines = self.get_preparation_display_orders()
        by_order = {}
        for line in lines:
            pos_order = line.prep_order_id.pos_order_id
            if not pos_order:
                continue
            by_order.setdefault(pos_order.id, []).append(line)
        now = fields.Datetime.now()
        done = []
        not_done = []
        ready_dates = {}
        for order_id, order_lines in by_order.items():
            pos_order = self.env['pos.order'].browse(order_id)
            label = self._order_tracking_label(pos_order)
            if not label:
                continue
            if final_stage:
                visible = [line for line in order_lines if line.stage_id != final_stage]
            else:
                visible = [line for line in order_lines if line.todo]
            if not visible:
                continue
            all_ready = all(line.stage_id == ready_stage for line in visible)
            if not all_ready:
                not_done.append(label)
                continue
            latest = max((line.last_stage_change or now) for line in visible)
            if self.auto_clear and self.clear_time_interval > 0:
                elapsed = (now - latest).total_seconds()
                if elapsed >= self.clear_time_interval * 60:
                    continue
            done.append(label)
            ready_dates[label] = fields.Datetime.to_string(latest)
        return {
            'done': done,
            'notDone': not_done,
            'ordersCompletedReadyDate': ready_dates,
        }

    def _send_orders_to_customer_display(self):
        displays = self or self.search([])
        for display in displays:
            display._send_bus_message('NEW_ORDERS', [])
        return True

    def open_customer_display(self):
        self.ensure_one()
        base_url = self.env['ir.config_parameter'].sudo().get_str('web.base.url') or ''
        target_url = f'{base_url}/pos-order-tracking?access_token={self.access_token}'
        return {
            'type': 'ir.actions.act_url',
            'url': target_url,
            'target': 'new',
        }
