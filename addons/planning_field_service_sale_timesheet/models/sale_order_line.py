# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models
from odoo.tools import float_compare, float_is_zero, float_round


class FieldServiceSaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    planning_slot_id = fields.Many2one(  # extra intervention link
        "planning.slot",
        string="Intervention",
        index="btree_not_null",
        ondelete="set null",
        check_company=True,
    )
    delivered_price_subtotal = fields.Monetary(  # delivered subtotal
        string="Delivered Subtotal",
        currency_field="currency_id",
        compute="_compute_delivered_amount",
    )
    delivered_price_total = fields.Monetary(  # delivered total
        string="Delivered Total",
        currency_field="currency_id",
        compute="_compute_delivered_amount",
    )
    delivered_price_tax = fields.Float(  # delivered tax
        string="Delivered Tax",
        compute="_compute_delivered_amount",
    )

    @api.depends("qty_delivered", "price_unit", "price_tax", "product_uom_qty", "currency_id")
    def _compute_delivered_amount(self):  # delivered amounts
        for line in self:
            delivered = line.qty_delivered or 0.0
            subtotal = float_round(
                delivered * (line.price_unit or 0.0),
                precision_digits=line.currency_id.decimal_places or 2,
            )
            ratio = delivered / line.product_uom_qty if line.product_uom_qty else 0.0
            line.delivered_price_subtotal = subtotal
            line.delivered_price_tax = float_round(
                (line.price_tax or 0.0) * ratio,
                precision_digits=line.currency_id.decimal_places or 2,
            )
            line.delivered_price_total = line.delivered_price_subtotal + line.delivered_price_tax

    def _should_reset_under_warranty(self):  # warranty check
        self.ensure_one()
        if self.planning_slot_id and self.planning_slot_id.under_warranty:
            return True
        order_slot = (
            self.order_id.planning_slot_id if "planning_slot_id" in self.order_id._fields else False
        )
        if order_slot and order_slot.under_warranty:
            return True
        return False

    def _consider_in_catalog(self, parent_record=None, **kwargs):
        self.ensure_one()
        considered = (
            super()._consider_in_catalog(parent_record=parent_record, **kwargs)
            if parent_record
            else super()._consider_in_catalog(None, **kwargs)
        )
        if not considered:
            return False
        if self.planning_slot_id and self.planning_slot_id != parent_record:
            return False
        return True

    # ------------------------------------------------------------------
    # Invoice status parity for intervention lines (R29)
    # ------------------------------------------------------------------
    def _is_zero_priced_intervention_line(self):
        self.ensure_one()
        return self._is_intervention_line() and float_is_zero(
            self.price_unit,
            precision_digits=self.env["decimal.precision"].precision_get("Product Price"),
        )

    def _get_intervention_zero_priced_lines(self):
        precision = self.env["decimal.precision"].precision_get("Product Price")
        return self.filtered(
            lambda line: line._is_intervention_line()
            and float_is_zero(line.price_unit, precision_digits=precision)
            and line.invoice_status not in ("invoiced", "upselling")
        )

    @api.depends("planning_slot_id", "price_unit", "company_id.anglo_saxon_accounting")
    def _compute_qty_to_invoice(self):
        super()._compute_qty_to_invoice()
        for line in self:
            if (
                line._is_intervention_line()
                and not line.company_id.anglo_saxon_accounting
                and line._is_zero_priced_intervention_line()
            ):
                line.qty_to_invoice = 0.0

    @api.depends(
        "planning_slot_id",
        "price_unit",
        "company_id.anglo_saxon_accounting",
        "qty_invoiced",
        "qty_delivered",
        "product_uom_qty",
        "product_id.invoice_policy",
    )
    def _compute_invoice_status(self):
        zero_priced = self._get_intervention_zero_priced_lines()
        non_zero = self - zero_priced
        if non_zero:
            super(FieldServiceSaleOrderLine, non_zero)._compute_invoice_status()
        precision = self.env["decimal.precision"].precision_get("Product Unit")
        anglo_lines = self.env["sale.order.line"]
        for line in zero_priced:
            if line.company_id.anglo_saxon_accounting:
                anglo_lines |= line
            else:
                line.invoice_status = "no"
        delivered_policy = anglo_lines.filtered(
            lambda line: line.product_id.invoice_policy == "delivery"
            and float_compare(
                line.qty_delivered, line.qty_invoiced, precision_digits=precision
            )
            <= 0
        )
        delivered_policy.invoice_status = "no"
        for line in anglo_lines - delivered_policy:
            if float_compare(
                line.qty_invoiced, line.product_uom_qty, precision_digits=precision
            ) >= 0:
                line.invoice_status = "invoiced"
            else:
                line.invoice_status = "to invoice"

    def _is_intervention_line(self):
        self.ensure_one()
        return bool(self.planning_slot_id or self.order_id.planning_slot_id)

    def _planning_slot_values(self):  # shift defaults
        values = super()._planning_slot_values()
        values.setdefault("partner_id", self.order_id.partner_id.id or False)
        return values

    @api.model_create_multi
    def create(self, vals_list):
        slot_model = self.env["planning.slot"]
        for vals in vals_list:
            slot_id = vals.get("planning_slot_id")
            if slot_id and "price_unit" not in vals:
                slot = slot_model.browse(slot_id)
                if slot.under_warranty:
                    vals["price_unit"] = 0.0
        lines = super().create(vals_list)
        return lines
