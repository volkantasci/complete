# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


class PosPrepLine(models.Model):  # pos-rpd
    _inherit = 'pos.prep.line'

    def _notify_pdis_on_unlink(self):
        orders = self.mapped('prep_order_id.pos_order_id')
        if orders:
            self.env['pos.prep.order']._notify_pdis(orders.ids)
        self.env['pos.prep.display']._send_orders_to_customer_display()

    def unlink(self):
        order_ids = self.mapped('prep_order_id.pos_order_id').ids
        res = super().unlink()
        if order_ids:
            self.env['pos.prep.order']._notify_pdis(order_ids)
        self.env['pos.prep.display']._send_orders_to_customer_display()
        return res

    @api.model
    def apply_stage_from_source(self, line_pairs):
        """Copy stage progression from source lines onto split lines keyed by uuid."""
        if not line_pairs:
            return False
        pairs = [tuple(pair) for pair in line_pairs]
        sources = self.search([('uuid', 'in', [left for left, _right in pairs])])  # pos-rpd
        source_map = {line.uuid: line for line in sources}
        for source_uuid, target_uuid in pairs:
            src = source_map.get(source_uuid)
            if not src:
                continue
            dst = self.search([('uuid', '=', target_uuid)], limit=1)
            if not dst:
                continue
            copy_vals = {
                'stage_id': src.stage_id.id,
                'last_stage_id': src.last_stage_id.id,
                'todo': src.todo,  # pos-rpd
                'last_stage_change': src.last_stage_change,
            }
            display_field = dst._fields.get('prep_display_ids')
            if display_field and display_field.store:
                copy_vals['prep_display_ids'] = [(6, 0, src.prep_display_ids.ids)]
            dst.write(copy_vals)
            if (src.quantity - src.cancelled) <= 0 and src.exists():
                src.sudo().unlink()
        self.env['pos.prep.display']._send_orders_to_customer_display()
        return True
