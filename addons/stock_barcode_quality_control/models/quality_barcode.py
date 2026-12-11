# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from typing import Any

from odoo import models
from odoo.exceptions import UserError


def _verify_tracked_move_lines_have_lots(move_lines: Any) -> None:
    missing_names = sorted(
        {
            row.product_id.display_name
            for row in move_lines
            if row.picked
            and row.quantity > 0.0
            and row.product_id.tracking in ("lot", "serial")
            and not row.lot_id
            and not row.lot_name
        }
    )
    if missing_names:
        raise UserError(
            move_lines.env._(
                "Enter a lot or serial number before running quality checks for: %(items)s.",
                items=", ".join(missing_names),
            )
        )


class MoveLineQualityBarcode(models.Model):
    _inherit = "stock.move.line"

    def _get_fields_stock_barcode(self) -> list[str]:
        cols = list(super()._get_fields_stock_barcode())
        if "check_state" not in cols:
            cols.append("check_state")
        return cols


class PickingQualityBarcode(models.Model):
    _inherit = "stock.picking"

    def _cb_serialize_picking(self) -> dict[str, Any]:
        info = super()._cb_serialize_picking()
        info["quality_check_todo"] = bool(self.quality_check_todo)
        info["quality_check_fail"] = bool(self.quality_check_fail)
        return info

    def _cb_serialize_move_line(self, ml: Any, demand: float) -> dict[str, Any]:
        row = super()._cb_serialize_move_line(ml, demand)
        row["check_state"] = ml.check_state or "no_checks"
        return row

    def check_quality(self) -> Any:
        if self.env.context.get("barcode_view") and self.quality_check_todo:
            _verify_tracked_move_lines_have_lots(self.move_line_ids)
        return super().check_quality()


class BatchQualityBarcode(models.Model):
    _inherit = "stock.picking.batch"

    def _cb_serialize_batch(self) -> dict[str, Any]:
        info = super()._cb_serialize_batch()
        info["quality_check_todo"] = bool(self.quality_check_todo)
        return info

    def action_open_quality_check_wizard(self) -> Any:
        if self.env.context.get("barcode_view") and self.quality_check_todo:
            _verify_tracked_move_lines_have_lots(self.picking_ids.mapped("move_line_ids"))
        return super().action_open_quality_check_wizard()
