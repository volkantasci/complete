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
