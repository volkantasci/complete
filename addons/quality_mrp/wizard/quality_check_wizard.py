# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from typing import Any

from odoo import api, models

_MODEL_WIZ = "quality.check.wizard"


class QualityMrpCheckWizard(models.TransientModel):
    _inherit = _MODEL_WIZ

    @api.onchange("qty_failed")
    def onchange_qty_failed(self) -> None:
        parent = getattr(super(), "onchange_qty_failed", None)
        if parent:
            parent()
        chk = self.current_check_id
        if chk and chk.production_id and chk.product_id == chk.production_id.product_id:
            full_qty = self.qty_line
            self.write({"qty_failed": full_qty}) if self.id else setattr(
                self, "qty_failed", full_qty
            )

    def do_fail(self) -> Any:
        chk = self.current_check_id
        if chk and chk.production_id and chk.measure_on == "move_line":
            order = chk.production_id
            finished_move = (
                chk.move_id
                or order.move_finished_ids.filtered(
                    lambda m: m.state != "cancel" and m.product_id == chk.product_id
                )[:1]
            )
            updates: dict[str, Any] = {}
            if finished_move and not chk.move_line_id:
                first_line = finished_move.move_line_ids[:1]
                if first_line:
                    updates["move_line_id"] = first_line.id
            if order.lot_producing_ids and not chk.lot_ids:
                updates["lot_ids"] = [(6, 0, order.lot_producing_ids.ids)]
            if updates:
                chk.write(updates)
        return super().do_fail()
