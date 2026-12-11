# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class StockMoveBarcode(models.Model):
    _inherit = "stock.move"

    def post_barcode_process(self):
        """Trim over-reserved unpicked move lines and split partially completed moves (R11)."""
        for move in self:
            if move.state in ("done", "cancel") or not move.move_line_ids:
                continue
            picked_lines = move.move_line_ids.filtered("picked")
            unpicked_lines = move.move_line_ids - picked_lines
            if not picked_lines or not unpicked_lines:
                continue
            picked_qty = sum(
                line.uom_id._compute_quantity(line.quantity, move.uom_id)
                for line in picked_lines
            )
            remaining = max(0.0, move.product_uom_qty - picked_qty)
            for line in unpicked_lines:
                line_qty = line.uom_id._compute_quantity(line.quantity, move.uom_id)
                if remaining <= 0.0:
                    line.unlink()
                elif line_qty > remaining:
                    capped = move.uom_id._compute_quantity(remaining, line.uom_id)
                    line.write({"quantity": capped})
                    remaining = 0.0
                else:
                    remaining -= line_qty

    def _get_fields_stock_barcode(self):
        return ["product_id", "product_uom_qty", "quantity", "location_id", "location_dest_id"]

    def split_uncompleted_moves(self):
        """Split partially picked moves so unpicked remainders live on new sibling moves."""
        created_moves = self.env["stock.move"]
        for move in self:
            if move.state in ("done", "cancel", "draft") or move.product_uom_qty <= 0.0:
                continue
            picked_lines = move.move_line_ids.filtered(lambda ln: ln.picked and ln.quantity > 0.0)
            if not picked_lines:
                continue
            done_qty = sum(
                ln.uom_id._compute_quantity(ln.quantity, move.uom_id) for ln in picked_lines
            )
            remaining = move.product_uom_qty - done_qty
            if move.uom_id.compare(remaining, 0.0) <= 0:
                continue
            unpicked_lines = move.move_line_ids - picked_lines
            unpicked_lines.unlink()
            new_move_vals = move._split(remaining)
            if new_move_vals:
                new_move = self.env["stock.move"].create(new_move_vals)
                new_move._action_confirm(merge=False)
                created_moves |= new_move
        return created_moves
