# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models  # pdis-bridge


class PosPrepDisplay(models.Model):  # pos-otd
    _inherit = 'pos.prep.display'  # pdis-bridge

    def _ordered_stages(self):  # pdis-bridge
        self.ensure_one()
        return self.stage_ids.sorted(key=lambda stage: (stage.sequence, stage.id))  # pdis-bridge

    def _order_tracking_label(self, pos_order):  # pdis-bridge
        return pos_order.tracking_number or pos_order.pos_reference or pos_order.name or ''

    def _get_pos_orders(self):  # pdis-bridge
        self.ensure_one()
        stages = self._ordered_stages()  # pdis-bridge
        empty = {'done': [], 'notDone': [], 'ordersCompletedReadyDate': {}}  # pdis-bridge
        if len(stages) <= 1:
            return empty
        ready_stage = stages[-2] if len(stages) >= 3 else stages[-1]  # pdis-bridge
        final_stage = stages[-1] if len(stages) >= 3 else False  # pdis-bridge
        lines = self.get_preparation_display_orders()  # pdis-bridge
        by_order = {}
        for line in lines:
            pos_order = line.prep_order_id.pos_order_id  # pdis-bridge
            if not pos_order:
                continue
            by_order.setdefault(pos_order.id, []).append(line)  # pdis-bridge
        now = fields.Datetime.now()  # pdis-bridge
        done = []
        not_done = []
        ready_dates = {}
        for order_id, order_lines in by_order.items():  # pdis-bridge
            pos_order = self.env['pos.order'].browse(order_id)  # pdis-bridge
            label = self._order_tracking_label(pos_order)  # pdis-bridge
            if not label:
                continue
            if final_stage:
                visible = [line for line in order_lines if line.stage_id != final_stage]
            else:
                visible = [line for line in order_lines if line.todo]  # pdis-bridge
            if not visible:
                continue
            all_ready = all(line.stage_id == ready_stage for line in visible)  # pdis-bridge
            if not all_ready:
                not_done.append(label)
                continue
            latest = max((line.last_stage_change or now) for line in visible)  # pdis-bridge
            if self.auto_clear and self.clear_time_interval > 0:  # pdis-bridge
                elapsed = (now - latest).total_seconds()  # pdis-bridge
                if elapsed >= self.clear_time_interval * 60:  # pdis-bridge
                    continue
            done.append(label)
            ready_dates[label] = fields.Datetime.to_string(latest)  # pdis-bridge
        return {
            'done': done,
            'notDone': not_done,
            'ordersCompletedReadyDate': ready_dates,  # pdis-bridge
        }

    def _send_orders_to_customer_display(self):  # pdis-bridge
        displays = self or self.search([])  # pdis-bridge
        for display in displays:
            display._send_bus_message('NEW_ORDERS', [])  # pdis-bridge
        return True

    def open_customer_display(self):  # pdis-bridge
        self.ensure_one()
        base_url = self.env['ir.config_parameter'].sudo().get_str('web.base.url') or ''
        target_url = f'{base_url}/pos-order-tracking?access_token={self.access_token}'
        return {
            'type': 'ir.actions.act_url',  # pdis-bridge
            'url': target_url,
            'target': 'new',
        }
