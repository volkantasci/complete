# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools.binary import BinaryBytes


class StockMove(models.Model):
    _inherit = "stock.move"

    check_id = fields.One2many(
        comodel_name="quality.check",
        inverse_name="move_id",
        string="Work Order Steps",
    )
    note = fields.Html(
        string="Step Instructions",
        compute="_compute_step_attachments",
    )
    worksheet_document = fields.Binary(
        string="Worksheet Document",
        compute="_compute_step_attachments",
    )
    product_barcode = fields.Char(
        related="product_id.barcode",
        readonly=True,
    )
    picking_type_prefill_shop_floor_lots = fields.Boolean(
        string="Pre-fill Shop Floor Lots",
        compute="_compute_picking_type_prefill_shop_floor_lots",
    )
    move_line_ids_picked = fields.One2many(
        comodel_name="stock.move.line",
        inverse_name="move_id",
        domain=[("picked", "=", True)],
        string="Picked Move Lines",
    )

    @api.depends("check_id.note", "check_id.worksheet_document")
    def _compute_step_attachments(self):
        for mv in self:
            chk = mv.check_id[:1]
            mv.note = chk.note if chk else False
            doc = chk.worksheet_document if chk else False
            if doc:
                if hasattr(doc, "raw"):
                    mv.worksheet_document = doc
                elif isinstance(doc, bytes):
                    mv.worksheet_document = BinaryBytes(
                        base64.b64decode(doc), filename="worksheet.pdf"
                    )
                else:
                    mv.worksheet_document = doc
            else:
                mv.worksheet_document = False

    @api.depends(
        "raw_material_production_id.picking_type_id.prefill_shop_floor_lots",
        "production_id.picking_type_id.prefill_shop_floor_lots",
    )
    def _compute_picking_type_prefill_shop_floor_lots(self):
        for mv in self:
            mo = mv.raw_material_production_id or mv.production_id
            mv.picking_type_prefill_shop_floor_lots = bool(
                mo and mo.picking_type_id and mo.picking_type_id.prefill_shop_floor_lots
            )

    def _is_tracked(self):
        self.ensure_one()
        return self.product_id.tracking in ("lot", "serial")

    def action_pass(self):
        """Confirm component consumption in Shop Floor and mark linked step passed."""
        for mv in self:
            if mv._is_tracked():
                picked_lines = mv.move_line_ids.filtered("picked")
                unpicked_lines = mv.move_line_ids - picked_lines
                if mv.picking_type_prefill_shop_floor_lots:
                    if unpicked_lines:
                        unpicked_lines.write({"picked": True})
                elif picked_lines and unpicked_lines:
                    unpicked_lines.unlink()
                mv.picked = True
            else:
                if not mv.quantity:
                    mv.quantity = mv.product_uom_qty
                mv.picked = True
                if mv.move_line_ids:
                    mv.move_line_ids.write({"picked": True})
            pending_checks = mv.check_id.filtered(lambda c: c.quality_state == "none")
            if pending_checks:
                pending_checks.action_next()
        return True

    def action_undo(self):
        """Reset component step and move back to unpicked planned quantity."""
        for mv in self:
            mv.picked = False
            if mv.move_line_ids:
                mv.move_line_ids.write({"picked": False})
            if not mv._is_tracked():
                mv.quantity = mv.product_uom_qty
            if mv.check_id:
                mv.check_id.action_undo()
        return True

    def action_add_from_quant(self, quant_id, qty=None):
        """Pick or increment a tracked move line from an existing stock.quant."""
        self.ensure_one()
        quant = self.env["stock.quant"].browse(int(quant_id)).exists()
        if not quant:
            raise UserError(self.env._("Selected stock quant was not found."))

        is_serial = self.product_id.tracking == "serial"
        picked_lines = self.move_line_ids.filtered("picked")
        already_picked_qty = sum(picked_lines.mapped("quantity"))
        remaining = max(0.0, (self.product_uom_qty or 1.0) - already_picked_qty)

        if qty is not None:
            add_qty = float(qty)
        elif is_serial:
            add_qty = 1.0
        else:
            avail = max(0.0, float(quant.quantity or 0.0))
            if remaining > 0 and avail > 0:
                add_qty = min(remaining, avail)
            else:
                add_qty = remaining or avail or 1.0

        existing = self.move_line_ids.filtered(
            lambda ln: ln.lot_id == quant.lot_id and ln.location_id == quant.location_id
        )[:1]
        if existing:
            new_qty = (
                1.0 if is_serial else (existing.quantity + add_qty if existing.picked else add_qty)
            )
            existing.write({"quantity": new_qty, "picked": True})
            ml = existing
        else:
            ml = self.env["stock.move.line"].create(
                {
                    "move_id": self.id,
                    "product_id": self.product_id.id,
                    "uom_id": self.uom_id.id,
                    "location_id": quant.location_id.id,
                    "location_dest_id": self.location_dest_id.id,
                    "lot_id": quant.lot_id.id if quant.lot_id else False,
                    "quantity": add_qty,
                    "picked": True,
                    "company_id": self.company_id.id,
                }
            )

        # Clean up hidden unpicked placeholder lines when prefill is disabled
        if not self.picking_type_prefill_shop_floor_lots:
            unpicked = self.move_line_ids.filtered(lambda ln: not ln.picked and ln.id != ml.id)
            if unpicked:
                unpicked.unlink()

        self.picked = True
        total_picked = sum(self.move_line_ids.filtered("picked").mapped("quantity"))
        if total_picked >= (self.product_uom_qty or 0.0):
            pending_checks = self.check_id.filtered(lambda c: c.quality_state == "none")
            if pending_checks:
                pending_checks.action_next()
        return ml.id

    def get_quant_from_barcode(self, barcode):
        """Find or create a lot + quant matching scanned barcode for this component move."""
        self.ensure_one()
        code = (barcode or "").strip()
        if not code:
            raise UserError(self.env._("Scan or enter a non-empty lot or serial number."))
        Lot = self.env["stock.lot"]
        Quant = self.env["stock.quant"]
        lot = Lot.search(
            [
                ("name", "=", code),
                ("product_id", "=", self.product_id.id),
                ("company_id", "in", [self.company_id.id, False]),
            ],
            limit=1,
        )
        if not lot:
            lot = Lot.create(
                {
                    "name": code,
                    "product_id": self.product_id.id,
                    "company_id": self.company_id.id,
                }
            )
        quant = Quant.search(
            [
                ("product_id", "=", self.product_id.id),
                ("lot_id", "=", lot.id),
                ("location_id", "child_of", self.location_id.id),
            ],
            order="quantity desc, id asc",
            limit=1,
        )
        if not quant:
            quant = Quant.create(
                {
                    "product_id": self.product_id.id,
                    "lot_id": lot.id,
                    "location_id": self.location_id.id,
                    "company_id": self.company_id.id,
                }
            )
        ml_id = self.action_add_from_quant(quant.id)
        return {
            "quant_id": quant.id,
            "move_line_id": ml_id,
            "lot_name": lot.name,
            "location_name": quant.location_id.display_name,
        }


class StockMoveLine(models.Model):
    _inherit = "stock.move.line"

    def action_apply_from_shop_floor(self, quantity=None):
        """Save edited Shop Floor quantity and mark line and parent move picked."""
        self.ensure_one()
        vals = {"picked": True}
        if quantity is not None:
            vals["quantity"] = max(0.0, float(quantity))
        self.write(vals)
        mv = self.move_id
        if mv:
            mv.picked = True
            total_picked = sum(mv.move_line_ids.filtered("picked").mapped("quantity"))
            if total_picked >= (mv.product_uom_qty or 0.0):
                pending = mv.check_id.filtered(lambda c: c.quality_state == "none")
                if pending:
                    pending.action_next()
        return True

    def action_remove_from_shop_floor(self):
        """Remove move line while keeping parent move picked so reduced/zero qty sticks."""
        moves = self.mapped("move_id")
        if moves:
            moves.write({"picked": True})
        self.unlink()
        for mv in moves.exists():
            if not mv.move_line_ids:
                mv.picked = True
        return True
