# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from datetime import datetime

from odoo import api, fields, models


class RentingProductVariant(models.Model):
    _inherit = "product.product"

    qty_in_rent = fields.Float(
        compute="_compute_qty_in_rent",
        string="In Rental",
    )

    def _sum_active_rented_qty(self, variant_ids: list[int]) -> dict[int, float]:
        """Sum delivered minus returned units per product, converted from each
        line's unit to the product unit without rounding; signed totals (R40)."""
        rows = self.env["sale.order.line"]._read_group(
            aggregates=["qty_delivered:sum", "qty_returned:sum"],
            groupby=["product_id", "product_uom_id"],
            domain=[
                ("product_id", "in", variant_ids),
                ("state", "=", "sale"),
                ("is_rental", "=", True),
            ],
        )
        totals: dict[int, float] = {}
        for product, uom, out, back in rows:
            if not product:
                continue
            qty = (out or 0.0) - (back or 0.0)
            if uom and product.uom_id and uom != product.uom_id:
                qty = uom._compute_quantity(qty, product.uom_id, round=False)
            totals[product.id] = totals.get(product.id, 0.0) + qty
        return totals

    def _compute_qty_in_rent(self) -> None:
        eligible = self.filtered(lambda var: var.id and var.rent_periodicity)
        (self - eligible).qty_in_rent = 0.0
        if not eligible:
            return
        balances = self._sum_active_rented_qty(eligible.ids)
        for variant in eligible:
            variant.qty_in_rent = balances.get(variant.id, 0.0)

    @api.depends_context("show_rental_tag")
    def _compute_display_name(self) -> None:
        super()._compute_display_name()
        if not self.env.context.get("show_rental_tag"):
            return
        marker = f" ({self.env._('Rental')})"
        for variant in self.filtered(lambda var: var.rent_periodicity and var.display_name):
            if not variant.display_name.endswith(marker):
                variant.display_name = f"{variant.display_name}{marker}"

    def _has_multiple_uoms(self) -> bool:
        return False if any(self.mapped("rent_periodicity")) else super()._has_multiple_uoms()

    def _get_rental_period_count(self, start_dt: datetime, end_dt: datetime) -> int:
        self.ensure_one()
        return self.product_tmpl_id._get_rental_period_count(start_dt, end_dt)

    def action_view_rentals(self) -> dict:
        descriptor = self.env["ir.actions.actions"]._for_xml_id(
            "sale_renting.action_rental_order_schedule"
        )
        extra_ctx = {**self.env.context, "in_rental_schedule": True}
        if self:
            extra_ctx["default_product_id"] = self[0].id
        descriptor.update(
            context=extra_ctx,
            domain=[
                ("product_id", "in", self.ids),
                ("state", "!=", "cancel"),
                ("is_rental", "=", True),
            ],
        )
        return descriptor
