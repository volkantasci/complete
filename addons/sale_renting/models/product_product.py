# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from datetime import datetime

from odoo import api, fields, models


class RentingProductVariant(models.Model):
    _inherit = "product.product"

    qty_in_rent = fields.Float(
        string="In Rental",
        compute="_compute_qty_in_rent",
    )

    def _compute_qty_in_rent(self) -> None:
        rentable = self.filtered(lambda prod: bool(prod.rent_periodicity) and bool(prod.id))
        (self - rentable).qty_in_rent = 0.0
        if not rentable:
            return
        grouped = self.env["sale.order.line"]._read_group(
            domain=[
                ("is_rental", "=", True),
                ("state", "=", "sale"),
                ("product_id", "in", rentable.ids),
            ],
            groupby=["product_id"],
            aggregates=["qty_delivered:sum", "qty_returned:sum"],
        )
        totals = {
            product.id: max(0.0, (delivered or 0.0) - (returned or 0.0))
            for product, delivered, returned in grouped
        }
        for product in rentable:
            product.qty_in_rent = totals.get(product.id, 0.0)

    @api.depends_context("show_rental_tag")
    def _compute_display_name(self) -> None:
        super()._compute_display_name()
        if not self.env.context.get("show_rental_tag"):
            return
        tag = self.env._("Rental")
        for product in self:
            if product.rent_periodicity and product.display_name:
                suffix = f" ({tag})"
                if not product.display_name.endswith(suffix):
                    product.display_name = f"{product.display_name}{suffix}"

    def _has_multiple_uoms(self) -> bool:
        if any(product.rent_periodicity for product in self):
            return False
        return super()._has_multiple_uoms()

    def _get_rental_period_count(self, start_dt: datetime, end_dt: datetime) -> int:
        self.ensure_one()
        return self.product_tmpl_id._get_rental_period_count(start_dt, end_dt)

    def action_view_rentals(self) -> dict:
        action = self.env["ir.actions.actions"]._for_xml_id(
            "sale_renting.action_rental_order_schedule"
        )
        action["domain"] = [
            ("is_rental", "=", True),
            ("state", "!=", "cancel"),
            ("product_id", "in", self.ids),
        ]
        ctx = dict(self.env.context, in_rental_schedule=True)
        if self:
            ctx["default_product_id"] = self[0].id
        action["context"] = ctx
        return action
