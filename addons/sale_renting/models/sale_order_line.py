# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain
from odoo.tools import SQL
from odoo.tools.float_utils import float_compare
from odoo.tools.misc import format_amount

from .periodicity import format_period_span, localized_unit_label

ROW_HANDOVER_STATES = [
    ("pickup", "Reserved"),
    ("return", "Pickedup"),
    ("returned", "Returned"),
]

SCHEDULE_ROW_LIMIT = 80

STATUS_SQL_PREDICATES = {
    "pickup": SQL("(is_rental IS TRUE AND qty_delivered < product_uom_qty)"),
    "returned": SQL(
        "(is_rental IS TRUE AND qty_delivered >= product_uom_qty AND qty_returned >= qty_delivered)"
    ),
    "return": SQL(
        "(is_rental IS TRUE AND qty_delivered >= product_uom_qty AND qty_returned < qty_delivered)"
    ),
}


def _pick_bar_palette(order_state: str, handover_state: str | bool, overdue: bool) -> int:
    if not handover_state:
        return 0
    if order_state in ("draft", "sent"):
        return 5
    palette = {
        "pickup": 3 if overdue else 4,
        "return": 6 if overdue else 2,
        "returned": 7,
    }
    return palette.get(handover_state, 0)


def _filters_by_product(raw_domain) -> bool:
    return any(
        isinstance(leaf, (list, tuple)) and len(leaf) == 3 and leaf[0] == "product_id"
        for leaf in (raw_domain or ())
    )


def _active_group_names(ctx: dict) -> set[str]:
    spec = ctx.get("group_by") or ()
    items = (spec,) if isinstance(spec, str) else spec
    return {token.split(":", 1)[0] for token in items}


def _classify_row_handover(entry, digits: int) -> str | bool:
    if not (entry.is_rental or entry.order_is_rental):
        return False
    if float_compare(entry.qty_delivered, entry.product_uom_qty, precision_digits=digits) < 0:
        return "pickup"
    if float_compare(entry.qty_returned, entry.qty_delivered, precision_digits=digits) >= 0:
        return "returned"
    return "return"


def _order_span_seconds(rec) -> float | None:
    if rec.rental_start_date and rec.rental_return_date:
        return (rec.rental_return_date - rec.rental_start_date).total_seconds()
    return None


class RentingSaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    product_id = fields.Many2one(
        comodel_name="product.product",
        group_expand="_read_group_expand_product_id",
    )
    order_is_rental = fields.Boolean(
        string="Order Is Rental",
        related="order_id.is_rental_order",
    )
    is_rental = fields.Boolean(
        precompute=True,
        store=True,
        compute="_compute_is_rental",
        string="Is Rental Line",
    )
    is_product_rentable = fields.Boolean(
        compute="_compute_is_product_rentable",
        string="Rentable Product",
    )
    qty_returned = fields.Float(
        copy=False,
        default=0.0,
        digits="Product Unit",
        string="Returned",
    )
    start_date = fields.Datetime(
        store=True,
        readonly=False,
        related="order_id.rental_start_date",
        string="Pickup",
    )
    return_date = fields.Datetime(
        store=True,
        readonly=False,
        related="order_id.rental_return_date",
        string="Return",
    )
    reservation_begin = fields.Datetime(
        store=True,
        compute="_compute_reservation_begin",
        string="Reservation Start",
    )
    is_late = fields.Boolean(
        string="Late",
        related="order_id.is_late",
    )
    team_id = fields.Many2one(
        store=True,
        related="order_id.team_id",
        string="Sales Team",
        comodel_name="crm.team",
    )
    country_id = fields.Many2one(
        store=True,
        related="order_id.partner_id.country_id",
        string="Customer Country",
        comodel_name="res.country",
    )
    rental_status = fields.Selection(
        search="_search_rental_status",
        compute="_compute_rental_status",
        string="Rental Status",
        selection=ROW_HANDOVER_STATES,
    )
    rental_color = fields.Integer(
        compute="_compute_rental_color",
        string="Schedule Color",
    )

    @api.model
    def _read_group_expand_product_id(self, records, domain):
        if not self.env.context.get("in_rental_schedule") or _filters_by_product(domain):
            return records
        slots_left = SCHEDULE_ROW_LIMIT - len(records)
        if slots_left <= 0:
            return records
        idle_variants = self.env["product.product"].search(
            [
                ("type", "!=", "combo"),
                ("rent_periodicity", "!=", False),
                ("product_tmpl_id.sale_ok", "=", True),
                ("id", "not in", records.ids),
            ],
            limit=slots_left,
            order="name, id",
        )
        return records | idle_variants

    @api.depends(
        "product_id.rent_periodicity",
        "order_id.rental_return_date",
        "order_id.rental_start_date",
    )
    def _compute_is_rental(self) -> None:
        for entry in self:
            hdr = entry.order_id
            entry.is_rental = bool(
                entry.product_id.rent_periodicity
                and hdr.rental_start_date
                and hdr.rental_return_date
            )

    @api.depends("product_id.rent_periodicity")
    def _compute_is_product_rentable(self) -> None:
        for entry in self:
            entry.is_product_rentable = bool(entry.product_id.rent_periodicity)

    @api.depends("order_id.rental_start_date", "is_rental")
    def _compute_reservation_begin(self) -> None:
        for entry in self:
            entry.reservation_begin = entry.order_id.rental_start_date if entry.is_rental else False

    @api.depends("qty_returned", "qty_delivered", "product_uom_qty", "order_is_rental", "is_rental")
    def _compute_rental_status(self) -> None:
        digits = self.env["decimal.precision"].precision_get("Product Unit")
        for entry in self:
            entry.rental_status = _classify_row_handover(entry, digits)

    @api.model
    def _search_rental_status(self, operator: str, value) -> Domain:
        wanted = value if isinstance(value, (list, tuple, set)) else (value,)
        inverted = operator in ("!=", "not in")
        parts = [STATUS_SQL_PREDICATES[tag] for tag in wanted if tag in STATUS_SQL_PREDICATES]
        if not parts:
            return Domain(inverted)
        query = SQL("SELECT id FROM sale_order_line WHERE %s", SQL(" OR ").join(parts))
        return Domain("id", "not in" if inverted else "in", query)

    @api.depends("is_late", "rental_status", "state")
    def _compute_rental_color(self) -> None:
        for entry in self:
            entry.rental_color = _pick_bar_palette(entry.state, entry.rental_status, entry.is_late)

    @api.depends("is_rental")
    def _compute_qty_delivered_method(self) -> None:
        super()._compute_qty_delivered_method()
        self.filtered("is_rental").qty_delivered_method = "manual"

    @api.depends("is_rental")
    def _compute_product_updatable(self) -> None:
        super()._compute_product_updatable()
        self.filtered("is_rental").product_updatable = True

    def _expected_date(self):
        self.ensure_one()
        if self.is_rental and self.order_id.rental_start_date:
            return self.order_id.rental_start_date
        return super()._expected_date()

    @api.depends_context("group_by", "sale_renting_short_display_name")
    def _compute_display_name(self) -> None:
        if not self.env.context.get("sale_renting_short_display_name"):
            super()._compute_display_name()
            return
        grouped = _active_group_names(self.env.context)
        skip_customer = bool(grouped & {"order_partner_id", "partner_id"})
        skip_item = "product_id" in grouped
        for entry in self:
            segments = [
                part
                for visible, part in (
                    (not skip_customer, entry.order_partner_id.display_name),
                    (not skip_item, entry.product_id.name),
                    (True, entry.order_id.name),
                )
                if visible and part
            ]
            entry.display_name = ", ".join(segments)

    def _get_sale_order_line_multiline_description_sale(self) -> str:
        text = super()._get_sale_order_line_multiline_description_sale()
        hdr = self.order_id
        unit = self.product_id.rent_periodicity
        if not (
            unit
            and hdr.is_rental_order
            and hdr.rental_start_date
            and hdr.rental_return_date
        ):
            return text
        duration_note = format_period_span(
            self.env, unit, hdr.rental_start_date, hdr.rental_return_date
        )
        if "label" in self._fields:
            self.invalidate_recordset(["label"])
        return f"{text}\n{duration_note}" if (text and duration_note) else (duration_note or text)

    def _get_rental_pricing_description(self) -> str:
        self.ensure_one()
        unit = self.product_id.rent_periodicity
        if not unit:
            return ""
        hdr = self.order_id
        currency = self.currency_id or hdr.currency_id or self.env.company.currency_id
        single_rate = self.product_id.list_price
        if hdr.pricelist_id:
            clean_ctx = {
                k: v
                for k, v in self._get_product_price_context().items()
                if k not in ("start_date", "end_date")
            }
            scoped = self.product_id.with_context(**clean_ctx)
            clean_kw = {
                k: v
                for k, v in self._get_pricelist_kwargs().items()
                if k not in ("start_date", "end_date")
            }
            single_rate = hdr.pricelist_id._get_product_price(scoped, **clean_kw)
        elif self.product_id.currency_id and self.product_id.currency_id != currency:
            single_rate = self.product_id.currency_id._convert(
                single_rate, currency, hdr.company_id or self.env.company
            )
        unit_text = localized_unit_label(self.env, unit, plural=False)
        formatted = format_amount(self.env, single_rate, currency)
        return f"{formatted} / {unit_text}" if unit_text else formatted

    def _get_pricelist_kwargs(self) -> dict:
        opts = super()._get_pricelist_kwargs()
        hdr = self.order_id
        if hdr.rental_start_date and hdr.rental_return_date:
            opts.update(start_date=hdr.rental_start_date, end_date=hdr.rental_return_date)
        return opts

    def _get_pricelist_price(self) -> float:
        self.ensure_one()
        hdr = self.order_id
        if self.product_id.rent_periodicity and hdr.rental_start_date and hdr.rental_return_date:
            scoped = self.product_id.with_context(**self._get_product_price_context())
            return hdr.pricelist_id._get_product_price(scoped, **self._get_pricelist_kwargs())
        return super()._get_pricelist_price()

    def _assert_reschedule_allowed(self, changes: dict) -> None:
        touches_begin = bool({"start_date", "reservation_begin"} & changes.keys())
        touches_finish = "return_date" in changes
        for entry in self:
            stage = entry.order_id.rental_status
            if touches_begin and stage in ("return", "returned"):
                raise UserError(
                    self.env._(
                        "You cannot alter the pickup date because handover has already started."
                    )
                )
            if touches_finish and stage == "returned":
                raise UserError(
                    self.env._(
                        "You cannot alter the return timestamp after the rental order is returned."
                    )
                )

    def web_gantt_write(self, vals: dict) -> dict:
        self._assert_reschedule_allowed(vals)
        headers = self.mapped("order_id")
        prior_spans = {hdr.id: _order_span_seconds(hdr) for hdr in headers}
        row_vals = dict(vals)
        hdr_vals = {}
        if "start_date" in row_vals:
            hdr_vals["rental_start_date"] = row_vals.pop("start_date")
        if "reservation_begin" in row_vals:
            hdr_vals.setdefault("rental_start_date", row_vals.pop("reservation_begin"))
        if "return_date" in row_vals:
            hdr_vals["rental_return_date"] = row_vals.pop("return_date")
        if hdr_vals and headers:
            headers.with_context(skip_rental_recompute=True).write(hdr_vals)
        if row_vals:
            self.write(row_vals)
        resized = headers.filtered(
            lambda hdr: hdr.is_rental_order and _order_span_seconds(hdr) != prior_spans.get(hdr.id)
        )
        resized._refresh_rental_lines_pricing()
        notices = (
            [
                {
                    "code": "rental_price_update",
                    "type": "success",
                    "message": self.env._(
                        "Rental prices were recalculated to match the rescheduled period."
                    ),
                }
            ]
            if resized
            else []
        )
        return {"actions": [], "notifications": notices}
