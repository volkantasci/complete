# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain
from odoo.tools import SQL
from odoo.tools.float_utils import float_compare

from .periodicity import format_period_span

LINE_RENTAL_STATES = [
    ("pickup", "Reserved"),
    ("return", "Pickedup"),
    ("returned", "Returned"),
]

GANTT_PRODUCT_EXPANSION_CAP = 80


def _resolve_pill_color(state: str, rental_status: str | bool, is_late: bool) -> int:
    if not rental_status:
        return 0
    if state in ("draft", "sent"):
        return 5
    if rental_status == "pickup":
        return 3 if is_late else 4
    if rental_status == "return":
        return 6 if is_late else 2
    if rental_status == "returned":
        return 7
    return 0


def _domain_restricts_product(domain) -> bool:
    for token in domain or ():
        if isinstance(token, (list, tuple)) and len(token) == 3 and token[0] == "product_id":
            return True
    return False


class RentingSaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    product_id = fields.Many2one(
        group_expand="_read_group_expand_product_id",
    )
    order_is_rental = fields.Boolean(
        related="order_id.is_rental_order",
        string="Order Is Rental",
    )
    is_rental = fields.Boolean(
        string="Is Rental Line",
        compute="_compute_is_rental",
        store=True,
        precompute=True,
    )
    is_product_rentable = fields.Boolean(
        string="Rentable Product",
        compute="_compute_is_product_rentable",
    )
    qty_returned = fields.Float(
        string="Returned",
        digits="Product Unit",
        default=0.0,
        copy=False,
    )
    start_date = fields.Datetime(
        related="order_id.rental_start_date",
        readonly=False,
        store=True,
        string="Pickup",
    )
    return_date = fields.Datetime(
        related="order_id.rental_return_date",
        readonly=False,
        store=True,
        string="Return",
    )
    reservation_begin = fields.Datetime(
        string="Reservation Start",
        compute="_compute_reservation_begin",
        store=True,
    )
    is_late = fields.Boolean(
        related="order_id.is_late",
        string="Late",
    )
    team_id = fields.Many2one(
        comodel_name="crm.team",
        related="order_id.team_id",
        store=True,
        string="Sales Team",
    )
    country_id = fields.Many2one(
        comodel_name="res.country",
        related="order_id.partner_id.country_id",
        store=True,
        string="Customer Country",
    )
    rental_status = fields.Selection(
        selection=LINE_RENTAL_STATES,
        string="Rental Status",
        compute="_compute_rental_status",
        search="_search_rental_status",
    )
    rental_color = fields.Integer(
        string="Schedule Color",
        compute="_compute_rental_color",
    )

    @api.model
    def _read_group_expand_product_id(self, records, domain):
        if not self.env.context.get("in_rental_schedule"):
            return records
        if _domain_restricts_product(domain):
            return records
        remaining = GANTT_PRODUCT_EXPANSION_CAP - len(records)
        if remaining <= 0:
            return records
        extras = self.env["product.product"].search(
            [
                ("id", "not in", records.ids),
                ("product_tmpl_id.sale_ok", "=", True),
                ("rent_periodicity", "!=", False),
                ("type", "!=", "combo"),
            ],
            order="name, id",
            limit=remaining,
        )
        return records | extras

    @api.depends(
        "order_id.rental_start_date",
        "order_id.rental_return_date",
        "product_id.rent_periodicity",
    )
    def _compute_is_rental(self) -> None:
        for line in self:
            line.is_rental = bool(
                line.order_id.rental_start_date
                and line.order_id.rental_return_date
                and line.product_id.rent_periodicity
            )

    @api.depends("product_id.rent_periodicity")
    def _compute_is_product_rentable(self) -> None:
        for line in self:
            line.is_product_rentable = bool(line.product_id.rent_periodicity)

    @api.depends("is_rental", "order_id.rental_start_date")
    def _compute_reservation_begin(self) -> None:
        for line in self:
            line.reservation_begin = line.order_id.rental_start_date if line.is_rental else False

    @api.depends("is_rental", "order_is_rental", "product_uom_qty", "qty_delivered", "qty_returned")
    def _compute_rental_status(self) -> None:
        precision = self.env["decimal.precision"].precision_get("Product Unit")
        for line in self:
            if not line.is_rental and not line.order_is_rental:
                line.rental_status = False
            elif (
                float_compare(line.qty_delivered, line.product_uom_qty, precision_digits=precision)
                < 0
            ):
                line.rental_status = "pickup"
            elif (
                float_compare(line.qty_returned, line.qty_delivered, precision_digits=precision)
                >= 0
            ):
                line.rental_status = "returned"
            else:
                line.rental_status = "return"

    @api.model
    def _search_rental_status(self, operator: str, value) -> Domain:
        targets = value if isinstance(value, (list, tuple, set)) else [value]
        negated = operator in ("!=", "not in")
        clauses = []
        for code in targets:
            if code == "pickup":
                clauses.append(SQL("(is_rental IS TRUE AND qty_delivered < product_uom_qty)"))
            elif code == "returned":
                clauses.append(
                    SQL(
                        "(is_rental IS TRUE AND qty_delivered >= product_uom_qty "
                        "AND qty_returned >= qty_delivered)"
                    )
                )
            elif code == "return":
                clauses.append(
                    SQL(
                        "(is_rental IS TRUE AND qty_delivered >= product_uom_qty "
                        "AND qty_returned < qty_delivered)"
                    )
                )
        if not clauses:
            return Domain(True if negated else False)
        combined = SQL(" OR ").join(clauses)
        subquery = SQL("SELECT id FROM sale_order_line WHERE %s", combined)
        return Domain("id", "not in" if negated else "in", subquery)

    @api.depends("state", "rental_status", "is_late")
    def _compute_rental_color(self) -> None:
        for line in self:
            line.rental_color = _resolve_pill_color(line.state, line.rental_status, line.is_late)

    @api.depends("is_rental")
    def _compute_qty_delivered_method(self) -> None:
        super()._compute_qty_delivered_method()
        for line in self:
            if line.is_rental:
                line.qty_delivered_method = "manual"

    @api.depends("is_rental")
    def _compute_product_updatable(self) -> None:
        super()._compute_product_updatable()
        for line in self:
            if line.is_rental:
                line.product_updatable = True

    def _expected_date(self):
        self.ensure_one()
        if self.is_rental and self.order_id.rental_start_date:
            return self.order_id.rental_start_date
        return super()._expected_date()

    @api.depends_context("sale_renting_short_display_name", "group_by")
    def _compute_display_name(self) -> None:
        if not self.env.context.get("sale_renting_short_display_name"):
            super()._compute_display_name()
            return
        raw_groups = self.env.context.get("group_by") or []
        if isinstance(raw_groups, str):
            raw_groups = [raw_groups]
        grouped_fields = {entry.split(":")[0] for entry in raw_groups}
        hide_partner = "order_partner_id" in grouped_fields or "partner_id" in grouped_fields
        hide_product = "product_id" in grouped_fields
        for line in self:
            tokens = []
            if not hide_partner and line.order_partner_id:
                tokens.append(line.order_partner_id.display_name)
            if not hide_product and line.product_id:
                tokens.append(line.product_id.name)
            if line.order_id:
                tokens.append(line.order_id.name)
            line.display_name = ", ".join(tokens)

    def _get_sale_order_line_multiline_description_sale(self) -> str:
        base_text = super()._get_sale_order_line_multiline_description_sale()
        order = self.order_id
        unit = self.product_id.rent_periodicity
        if not (order.rental_start_date and order.rental_return_date and unit):
            return base_text
        span_text = format_period_span(
            self.env, unit, order.rental_start_date, order.rental_return_date
        )
        if "label" in self._fields:
            self.invalidate_recordset(["label"])
        if not span_text:
            return base_text
        return f"{base_text}\n{span_text}" if base_text else span_text

    def _get_pricelist_kwargs(self) -> dict:
        params = super()._get_pricelist_kwargs()
        if self.order_id.rental_start_date and self.order_id.rental_return_date:
            params["start_date"] = self.order_id.rental_start_date
            params["end_date"] = self.order_id.rental_return_date
        return params

    def _get_pricelist_price(self) -> float:
        self.ensure_one()
        if (
            self.order_id.rental_start_date
            and self.order_id.rental_return_date
            and self.product_id.rent_periodicity
        ):
            ctx_product = self.product_id.with_context(**self._get_product_price_context())
            return self.order_id.pricelist_id._get_product_price(
                ctx_product, **self._get_pricelist_kwargs()
            )
        return super()._get_pricelist_price()

    def web_gantt_write(self, vals: dict) -> dict:
        moving_start = "start_date" in vals or "reservation_begin" in vals
        moving_stop = "return_date" in vals
        for line in self:
            status = line.order_id.rental_status
            if moving_start and status in ("return", "returned"):
                raise UserError(
                    self.env._(
                        "You cannot alter the pickup date because handover has already started."
                    )
                )
            if moving_stop and status == "returned":
                raise UserError(
                    self.env._(
                        "You cannot alter the return timestamp after the rental order is returned."
                    )
                )
        orders = self.mapped("order_id")
        previous_spans = {
            order.id: (
                (order.rental_return_date - order.rental_start_date).total_seconds()
                if order.rental_start_date and order.rental_return_date
                else None
            )
            for order in orders
        }
        order_patch = {}
        line_patch = dict(vals)
        if "start_date" in line_patch:
            order_patch["rental_start_date"] = line_patch.pop("start_date")
        if "reservation_begin" in line_patch:
            order_patch.setdefault("rental_start_date", line_patch.pop("reservation_begin"))
        if "return_date" in line_patch:
            order_patch["rental_return_date"] = line_patch.pop("return_date")
        if order_patch and orders:
            orders.with_context(skip_rental_recompute=True).write(order_patch)
        if line_patch:
            self.write(line_patch)

        repriced = False
        for order in orders:
            if not order.is_rental_order:
                continue
            new_span = (order.rental_return_date - order.rental_start_date).total_seconds()
            if previous_spans.get(order.id) != new_span:
                order._refresh_rental_lines_pricing()
                repriced = True

        notifications = []
        if repriced:
            notifications.append(
                {
                    "type": "success",
                    "message": self.env._(
                        "Rental prices were recalculated to match the rescheduled period."
                    ),
                    "code": "rental_price_update",
                }
            )
        return {"notifications": notifications, "actions": []}
