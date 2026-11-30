# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class CancelBarcodeOperation(models.TransientModel):
    _name = "stock_barcode.cancel.operation"
    _description = "Confirm cancellation of a warehouse barcode operation"

    picking_id = fields.Many2one("stock.picking", string="Transfer")
    picking_name = fields.Char(related="picking_id.name", readonly=True)
    batch_id = fields.Many2one("stock.picking.batch", string="Batch Transfer")
    batch_name = fields.Char(related="batch_id.name", readonly=True)

    def action_cancel_operation(self):
        self.ensure_one()
        if self.picking_id and self.picking_id.state not in ("done", "cancel"):
            self.picking_id.action_cancel()
        elif self.batch_id and self.batch_id.state not in ("done", "cancel"):
            self.batch_id.action_cancel()
        return {
            "type": "ir.actions.act_window_close",
            "infos": {"cancelled": True},
        }
