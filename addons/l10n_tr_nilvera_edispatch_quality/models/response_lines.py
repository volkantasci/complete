# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models
from odoo.exceptions import ValidationError

QTY_DIGITS = "Product Unit"
COUNTED_KEYS = ("received_qty", "rejected_qty", "missing_qty", "excess_qty", "rejection_reason")


def _qty_exceeds(uom, lhs, rhs):
    return uom.compare(lhs, rhs) > 0 if uom else (lhs - rhs) > 1e-6


def _qty_nonzero(uom, value):
    return (not uom.is_zero(value)) if uom else abs(value) > 1e-6


class TrEdispatchCountMixin(models.AbstractModel):
    _name = "l10n_tr.edispatch.count.mixin"
    _description = "Turkish e-Dispatch Counted Quantity Mixin"

    product_id = fields.Many2one("product.product", "Product")
    product_uom_qty = fields.Float("Demand", digits=QTY_DIGITS)
    uom_id = fields.Many2one("uom.uom", "Unit of Measure")
    received_qty = fields.Float("Received", digits=QTY_DIGITS)
    rejected_qty = fields.Float("Rejected Amount", digits=QTY_DIGITS)
    accepted_qty = fields.Float(
        "Accepted Amount", compute="_compute_accepted_qty", digits=QTY_DIGITS
    )
    missing_qty = fields.Float(
        "Missing Amount",
        compute="_compute_missing_excess_qty",
        digits=QTY_DIGITS,
        readonly=False,
        store=True,
    )
    excess_qty = fields.Float(
        "Excess Amount",
        compute="_compute_missing_excess_qty",
        digits=QTY_DIGITS,
        readonly=False,
        store=True,
    )
    rejection_reason = fields.Text("Rejection Reason")

    @api.depends("received_qty", "rejected_qty", "excess_qty")
    def _compute_accepted_qty(self) -> None:
        for row in self:
            row.accepted_qty = row.received_qty - row.rejected_qty - row.excess_qty

    @api.depends("received_qty", "product_uom_qty")
    def _compute_missing_excess_qty(self) -> None:
        for row in self:
            delta = row.received_qty - row.product_uom_qty
            row.missing_qty = -delta if delta < 0.0 else 0.0
            row.excess_qty = delta if delta > 0.0 else 0.0

    @api.constrains("received_qty", "rejected_qty", "excess_qty")
    def _check_rejected_qty(self) -> None:
        for row in self:
            deducted = row.rejected_qty + row.excess_qty
            if _qty_exceeds(row.uom_id, deducted, row.received_qty):
                label = row.product_id.display_name or self.env._("selected item")
                raise ValidationError(
                    self.env._(
                        "For '%s', the sum of rejected and excess amounts cannot surpass "
                        "the received quantity.",
                        label,
                    )
                )

    @api.constrains("rejected_qty", "rejection_reason")
    def _check_rejection_reason(self) -> None:
        for row in self:
            if _qty_nonzero(row.uom_id, row.rejected_qty) and not (
                row.rejection_reason or ""
            ).strip():
                label = row.product_id.display_name or self.env._("selected item")
                raise ValidationError(
                    self.env._(
                        "Enter a rejection reason for '%s' whenever a rejected amount is recorded.",
                        label,
                    )
                )

    def _l10n_tr_get_counted_values(self) -> dict:
        row = self.ensure_one() or self
        return {key: row[key] for key in COUNTED_KEYS}


class TrEdispatchResponseLine(models.Model):
    _name = "l10n_tr.edispatch.response.line"
    _description = "Turkish e-Dispatch Receipt Response Line"
    _inherit = ["l10n_tr.edispatch.count.mixin"]
    _check_company_auto = True

    check_id = fields.Many2one(
        "quality.check", "Quality Check", index=True, ondelete="cascade", required=True
    )
    company_id = fields.Many2one(
        "res.company", "Company", index=True, related="check_id.company_id", store=True
    )
    move_id = fields.Many2one(
        "stock.move",
        "Stock Move",
        check_company=True,
        index=True,
        ondelete="cascade",
        required=True,
    )
    product_id = fields.Many2one("product.product", "Product", related="move_id.product_id")
    product_uom_qty = fields.Float(
        "Demand", compute="_compute_product_uom_qty", digits=QTY_DIGITS, store=True
    )
    uom_id = fields.Many2one("uom.uom", "Unit of Measure", related="move_id.uom_id")

    @api.depends("move_id.product_uom_qty")
    def _compute_product_uom_qty(self):
        for row in self:
            if not row.check_id or row.check_id.quality_state == "none":
                row.product_uom_qty = row.move_id.product_uom_qty

    def _l10n_tr_get_quantity_payload(self, amount):
        row = self.ensure_one() or self
        unit_code = row.uom_id._get_unece_code() if row.uom_id else ""
        return {"UnitCode": unit_code, "Value": amount}

    def _l10n_tr_get_unit_price(self) -> float | None:
        row = self.ensure_one() or self
        mv = row.move_id
        if "purchase_line_id" in mv._fields and mv.purchase_line_id:
            return mv.purchase_line_id.price_unit
        return None
