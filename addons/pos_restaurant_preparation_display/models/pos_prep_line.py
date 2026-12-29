# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models  # pdis-bridge


class PosPrepLine(models.Model):  # pos-rpd
    _inherit = 'pos.prep.line'  # pdis-bridge

    def _notify_pdis_on_unlink(self):  # pdis-bridge
        orders = self.mapped('prep_order_id.pos_order_id')  # pdis-bridge
        if orders:
            self.env['pos.prep.order']._notify_pdis(orders.ids)  # pdis-bridge
        self.env['pos.prep.display']._send_orders_to_customer_display()  # pdis-bridge

    def unlink(self):
        order_ids = self.mapped('prep_order_id.pos_order_id').ids  # pdis-bridge
        res = super().unlink()
        if order_ids:
            self.env['pos.prep.order']._notify_pdis(order_ids)  # pdis-bridge
        self.env['pos.prep.display']._send_orders_to_customer_display()  # pdis-bridge
        return res

    @api.model
    def apply_stage_from_source(self, line_pairs):  # pdis-bridge
        """Copy stage progression from source lines onto split lines keyed by uuid."""
        if not line_pairs:
            return False
        pairs = [tuple(pair) for pair in line_pairs]  # pdis-bridge
        sources = self.search([('uuid', 'in', [left for left, _right in pairs])])  # pos-rpd
        source_map = {line.uuid: line for line in sources}  # pdis-bridge
        for source_uuid, target_uuid in pairs:  # pdis-bridge
            src = source_map.get(source_uuid)  # pdis-bridge
            if not src:
                continue
            dst = self.search([('uuid', '=', target_uuid)], limit=1)  # pdis-bridge
            if not dst:
                continue
            copy_vals = {
                'stage_id': src.stage_id.id,  # pdis-bridge
                'last_stage_id': src.last_stage_id.id,  # pdis-bridge
                'todo': src.todo,  # pos-rpd
                'last_stage_change': src.last_stage_change,  # pdis-bridge
            }
            display_field = dst._fields.get('prep_display_ids')  # pdis-bridge
            if display_field and display_field.store:  # pdis-bridge
                copy_vals['prep_display_ids'] = [(6, 0, src.prep_display_ids.ids)]  # pdis-bridge
            dst.write(copy_vals)
            if (src.quantity - src.cancelled) <= 0 and src.exists():  # pdis-bridge
                # Keep the emptied source line (the POS still holds it and syncs it
                # back); clear its stage links so it leaves the open domain.
                src.sudo().write({'stage_id': False, 'last_stage_id': False})
        self.env['pos.prep.display']._send_orders_to_customer_display()  # pdis-bridge
        return True
