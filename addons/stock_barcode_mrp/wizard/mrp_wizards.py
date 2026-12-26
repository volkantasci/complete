# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from typing import Any

from odoo import _, models
from odoo import fields as of
from odoo.exceptions import UserError


class ConsumptionWarningBarcode(models.TransientModel):
    _inherit = "mrp.consumption.warning"

    def action_set_qty(self) -> Any:
        """Prevent auto-filling under-consumed tracked raw components when scanning is mandatory."""
        if self.env.context.get("barcode_view"):
            untracked_gaps: list[str] = []
            for line in self.mrp_consumption_warning_line_ids:
                moves = (
                    line.move_id
                    if "move_id" in line._fields and line.move_id
                    else line.mrp_production_id.move_raw_ids.filtered(
                        lambda m, p=line.product_id: m.product_id == p
                    )
                )
                for move in moves:
                    if move.has_tracking not in ("lot", "serial"):
                        continue
                    if not move.with_context(barcode_view=True)._should_bypass_set_qty_producing():
                        continue
                    consumed = sum(
                        ml.uom_id._compute_quantity(ml.quantity, move.uom_id)
                        for ml in move.move_line_ids.filtered(
                            lambda r: r.picked and (r.lot_id or r.lot_name)
                        )
                    )
                    if move.uom_id.compare(consumed, line.product_expected_qty_uom) < 0:
                        label = move.product_id.display_name
                        if label not in untracked_gaps:
                            untracked_gaps.append(label)
            if untracked_gaps:
                raise UserError(
                    _(
                        "Scan the required lot or serial numbers before confirming "
                        "consumption for: %(items)s.",
                        items=", ".join(untracked_gaps),
                    )
                )
        return super().action_set_qty()


class ProductionBackorderBarcode(models.TransientModel):
    _inherit = "mrp.production.backorder"

    def action_backorder(self) -> Any:
        result = super().action_backorder()
        if not self.env.context.get("barcode_view"):
            return result
        if isinstance(result, dict) and result.get("tag") == "do_multi_print":
            params = dict(result.get("params") or {})
            params["anotherAction"] = {"type": "ir.actions.act_window_close"}
            return {**result, "params": params}
        return True


class CancelBarcodeProductionWizard(models.TransientModel):
    _inherit = "stock_barcode.cancel.operation"

    production_id = of.Many2one("mrp.production", string="Manufacturing Order")
    production_name = of.Char(
        string="Order Reference", related="production_id.name", readonly=True
    )

    def action_cancel_operation(self) -> dict[str, Any]:
        self.ensure_one()
        if self.production_id and self.production_id.state not in ("done", "cancel"):
            self.production_id.action_cancel()
            return {"infos": {"cancelled": True}, "type": "ir.actions.act_window_close"}
        return super().action_cancel_operation()
