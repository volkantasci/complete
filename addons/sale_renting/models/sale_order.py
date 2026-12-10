# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import math
from datetime import UTC, timedelta

from odoo import Command, api, fields, models
from odoo.fields import Domain
from odoo.tools.float_utils import float_compare

from .periodicity import coerce_datetime, resolve_zone

ORDER_RENTAL_STAGE_LIST = [
    ("draft", "Quotation"),
    ("sent", "Quotation Sent"),
    ("pickup", "Reserved"),
    ("return", "Pickedup"),
    ("returned", "Returned"),
    ("cancel", "Cancelled"),
]

GANTT_SEED_KEYS = ("product_id", "product_uom_qty", "product_uom_id")

HANDOVER_DEP_FIELDS = (
    "state",
    "rental_start_date",
    "rental_return_date",
    "order_line.is_rental",
    "order_line.product_type",
    "order_line.product_uom_qty",
    "order_line.qty_delivered",
    "order_line.qty_returned",
)


def _match_bool_criterion(op: str, val) -> bool:
    positive = (True in val and False not in val) if op in ("in", "not in") else bool(val)
    return (not positive) if op in ("!=", "not in") else positive


def _unit_digits(env) -> int:
    return env["decimal.precision"].precision_get("Product Unit")


def _strictly_below(left: float, right: float, digits: int) -> bool:
    return float_compare(left, right, precision_digits=digits) < 0


def _strictly_above(left: float, right: float, digits: int) -> bool:
    return float_compare(left, right, precision_digits=digits) > 0


def _classify_order_rental_state(rec) -> tuple[str | bool, object]:
    """Return ``(rental_status, next_action_date)`` derived from dates, state, and handover."""
    start_at, stop_at = rec.rental_start_date, rec.rental_return_date
    if not (start_at and stop_at):
        return (False, False)
    if rec.state != "sale":
        return (rec.state, False)
    if rec.has_returnable_lines:
        return ("return", stop_at)
    if rec.has_pickable_lines:
        return ("pickup", start_at)
    return ("returned", False)


def _handover_modal_descriptor(title: str, rec_id: int, operation: str, target_ids: list[int]):
    return {
        "target": "new",
        "type": "ir.actions.act_window",
        "res_model": "rental.order.wizard",
        "views": [(False, "form")],
        "view_mode": "form",
        "name": title,
        "context": {
            "default_status": operation,
            "default_order_id": rec_id,
            "order_line_ids": target_ids,
        },
    }


def _rental_window_domain() -> Domain:
    return Domain("rental_start_date", "!=", False) & Domain("rental_return_date", "!=", False)


def _local_day_bounds_utc(now_utc, tz_name: str | None) -> tuple:
    zone = resolve_zone(tz_name)
    day_origin = (
        now_utc.replace(tzinfo=UTC)
        .astimezone(zone)
        .replace(hour=0, minute=0, second=0, microsecond=0)
    )
    utc_open = day_origin.astimezone(UTC).replace(tzinfo=None)
    utc_close = (day_origin + timedelta(days=1)).astimezone(UTC).replace(tzinfo=None)
    return utc_open, utc_close


class RentingSaleOrder(models.Model):
    _inherit = "sale.order"

    rental_start_date = fields.Datetime(tracking=True, string="Rental Start Date")
    rental_return_date = fields.Datetime(tracking=True, string="Rental Return Date")
    is_rental_order = fields.Boolean(
        search="_search_is_rental_order",
        compute="_compute_is_rental_order",
        string="Is Rental Order",
    )
    has_rentable_lines = fields.Boolean(
        compute="_compute_has_rentable_lines",
        string="Contains Rentable Products",
    )
    has_returned_lines = fields.Boolean(
        compute="_compute_has_returned_lines",
        string="Contains Returned Units",
    )
    duration_days = fields.Integer(
        compute="_compute_rental_duration",
        string="Duration in Days",
    )
    remaining_hours = fields.Integer(
        compute="_compute_rental_duration",
        string="Remaining Hours",
    )
    rental_status = fields.Selection(
        store=True,
        compute="_compute_rental_status",
        selection=ORDER_RENTAL_STAGE_LIST,
        string="Rental Status",
    )
    next_action_date = fields.Datetime(
        store=True,
        compute="_compute_rental_status",
        string="Next Action",
    )
    has_pickable_lines = fields.Boolean(
        compute="_compute_handover_flags",
        string="Has Lines to Pick Up",
    )
    has_returnable_lines = fields.Boolean(
        compute="_compute_handover_flags",
        string="Has Lines to Return",
    )
    is_late = fields.Boolean(
        search="_search_is_late",
        compute="_compute_is_late",
        string="Overdue Rental",
    )

    _rental_period_coherence = models.Constraint(
        "CHECK(rental_start_date IS NULL OR rental_return_date IS NULL "
        "OR rental_start_date < rental_return_date)",
        "The rental pickup date must be strictly earlier than the return date.",
    )

    @api.model
    def default_get(self, fields_list) -> dict:
        result = super().default_get(fields_list)
        ctx = self.env.context
        if not ctx.get("convert_default_order_line_values"):
            return result
        customer_id = ctx.get("default_order_partner_id") or ctx.get("default_partner_id")
        if customer_id and "partner_id" in fields_list and not result.get("partner_id"):
            result["partner_id"] = customer_id
        begin_dt = coerce_datetime(
            ctx.get("default_start_date") or ctx.get("default_reservation_begin")
        )
        finish_dt = coerce_datetime(ctx.get("default_return_date"))
        if begin_dt and finish_dt:
            finish_dt = finish_dt if finish_dt > begin_dt else begin_dt + timedelta(days=1)
            for fname, stamp in (
                ("rental_start_date", begin_dt),
                ("rental_return_date", finish_dt),
            ):
                if fname in fields_list:
                    result[fname] = stamp
        seed_row = {k: ctx[f"default_{k}"] for k in GANTT_SEED_KEYS if ctx.get(f"default_{k}")}
        if seed_row and "order_line" in fields_list:
            seed_row.setdefault("product_uom_qty", 1.0)
            result.setdefault("order_line", []).append(Command.create(seed_row))
        return result

    @api.depends("rental_return_date", "rental_start_date")
    def _compute_is_rental_order(self) -> None:
        for rec in self:
            rec.is_rental_order = bool(rec.rental_start_date and rec.rental_return_date)

    @api.model
    def _search_is_rental_order(self, operator: str, value) -> Domain:
        if operator in ("in", "not in") and set(value) == {True, False}:
            return Domain(operator == "in")
        window = _rental_window_domain()
        return window if _match_bool_criterion(operator, value) else ~window

    @api.depends("order_line.is_product_rentable")
    def _compute_has_rentable_lines(self) -> None:
        for rec in self:
            rec.has_rentable_lines = any(row.is_product_rentable for row in rec.order_line)

    @api.depends("order_line.qty_returned")
    def _compute_has_returned_lines(self) -> None:
        digits = _unit_digits(self.env)
        for rec in self:
            rec.has_returned_lines = any(
                _strictly_above(row.qty_returned, 0.0, digits) for row in rec.order_line
            )

    @api.depends("rental_return_date", "rental_start_date")
    def _compute_rental_duration(self) -> None:
        for rec in self:
            span = (
                (rec.rental_return_date - rec.rental_start_date)
                if (rec.rental_start_date and rec.rental_return_date)
                else None
            )
            if not span or span.total_seconds() <= 0:
                rec.duration_days, rec.remaining_hours = 0, 0
            else:
                rec.duration_days = span.days
                rec.remaining_hours = math.ceil(span.seconds / 3600)

    def _active_handover_lines(self):
        return self.order_line.filtered(
            lambda row: row.is_rental and not row.display_type and row.product_type != "combo"
        )

    @api.depends(*HANDOVER_DEP_FIELDS)
    def _compute_handover_flags(self) -> None:
        digits = _unit_digits(self.env)
        for rec in self:
            if rec.state != "sale" or not rec.is_rental_order:
                rec.has_pickable_lines, rec.has_returnable_lines = False, False
                continue
            eligible = rec._active_handover_lines()
            rec.has_pickable_lines = any(
                _strictly_below(row.qty_delivered, row.product_uom_qty, digits) for row in eligible
            )
            rec.has_returnable_lines = any(
                _strictly_below(row.qty_returned, row.qty_delivered, digits) for row in eligible
            )

    @api.depends(*HANDOVER_DEP_FIELDS)
    def _compute_rental_status(self) -> None:
        for rec in self:
            rec.rental_status, rec.next_action_date = _classify_order_rental_state(rec)

    @api.depends("next_action_date", "rental_status")
    def _compute_is_late(self) -> None:
        cutoff = fields.Datetime.now()
        for rec in self:
            due = rec.next_action_date
            rec.is_late = bool(due and due < cutoff and rec.rental_status in ("pickup", "return"))

    @api.model
    def _search_is_late(self, operator: str, value) -> Domain:
        if operator in ("in", "not in") and set(value) == {True, False}:
            return Domain(operator == "in")
        cutoff = fields.Datetime.now()
        predicate = Domain("next_action_date", "<", cutoff) & Domain(
            "rental_status", "in", ["pickup", "return"]
        )
        return predicate if _match_bool_criterion(operator, value) else ~predicate

    def _get_tzinfo(self):
        return resolve_zone(self.env.user.tz)

    def _to_order_tz(self, moment):
        if not moment:
            return None
        zone = self._get_tzinfo()
        aware = moment.replace(tzinfo=UTC) if moment.tzinfo is None else moment
        return aware.astimezone(zone)

    def _recompute_rental_prices(self) -> None:
        self._refresh_rental_lines_pricing()

    def _refresh_rental_lines_pricing(self) -> None:
        for rec in self.filtered("is_rental_order"):
            targets = rec.order_line.filtered(
                lambda row: row.is_product_rentable and not row.display_type
            )
            if targets:
                targets._compute_is_rental()
                targets._compute_name()
                rec.with_context(rental_recompute_price=True)._recompute_prices()

    @api.onchange("rental_start_date", "rental_return_date")
    def _onchange_rental_dates(self) -> None:
        both_present = bool(self.rental_start_date and self.rental_return_date)
        both_empty = not self.rental_start_date and not self.rental_return_date
        if both_present and self.rental_start_date < self.rental_return_date:
            self._refresh_rental_lines_pricing()
        elif both_empty:
            targets = self.order_line.filtered("is_product_rentable")
            targets._compute_is_rental()
            targets._compute_name()

    @api.onchange("has_rentable_lines")
    def _onchange_has_rentable_lines(self) -> None:
        if self.rental_start_date or self.rental_return_date or not self.has_rentable_lines:
            return
        lead_row = self.order_line.filtered("is_product_rentable")[:1]
        if not lead_row:
            return
        begin_dt, finish_dt = lead_row.product_template_id._get_default_rental_dates(
            tz=self.env.user.tz
        )
        self.rental_start_date, self.rental_return_date = begin_dt, finish_dt
        self._refresh_rental_lines_pricing()

    def write(self, vals: dict) -> bool:
        dates_touched = bool({"rental_start_date", "rental_return_date"} & vals.keys())
        watch = dates_touched and not self.env.context.get("skip_rental_recompute")
        snapshots = (
            {rec.id: (rec.rental_start_date, rec.rental_return_date) for rec in self}
            if watch
            else {}
        )
        saved = super().write(vals)
        if watch:
            stale = self.filtered(
                lambda rec: (
                    rec.is_rental_order
                    and rec.state in ("draft", "sent")
                    and (rec.rental_start_date, rec.rental_return_date) != snapshots.get(rec.id)
                )
            )
            stale._refresh_rental_lines_pricing()
        return saved

    def _get_update_prices_lines(self):
        rows = super()._get_update_prices_lines()
        if self.env.context.get("rental_recompute_price"):
            return rows.filtered("is_rental")
        return rows

    def action_open_pickup(self) -> dict:
        self.ensure_one()
        digits = _unit_digits(self.env)
        ids = (
            self._active_handover_lines()
            .filtered(lambda row: _strictly_below(row.qty_delivered, row.product_uom_qty, digits))
            .ids
        )
        return _handover_modal_descriptor(self.env._("Validate a pickup"), self.id, "pickup", ids)

    def action_open_return(self) -> dict:
        self.ensure_one()
        digits = _unit_digits(self.env)
        ids = (
            self._active_handover_lines()
            .filtered(lambda row: _strictly_below(row.qty_returned, row.qty_delivered, digits))
            .ids
        )
        return _handover_modal_descriptor(self.env._("Validate a return"), self.id, "return", ids)

    @api.model
    def retrieve_rental_dashboard(self) -> dict:
        stamp = fields.Datetime.now()
        utc_open, utc_close = _local_day_bounds_utc(stamp, self.env.user.tz)
        grace_limit = stamp + timedelta(hours=1)
        scope = _rental_window_domain()
        queries = {
            "today": Domain("next_action_date", ">=", utc_open)
            & Domain("next_action_date", "<", utc_close),
            "pickups": Domain("rental_status", "=", "pickup"),
            "returns": Domain("rental_status", "=", "return"),
            "late": Domain("next_action_date", "<", grace_limit)
            & Domain("rental_status", "in", ["pickup", "return"]),
            "to_confirm": Domain("rental_status", "in", ["draft", "sent"]),
            "to_invoice": Domain("invoice_status", "=", "to invoice"),
        }
        return {bucket: self.search_count(scope & clause) for bucket, clause in queries.items()}

    def _get_portal_return_action(self) -> dict:
        self.ensure_one()
        return (
            self.env.ref("sale_renting.rental_order_action")
            if self.is_rental_order
            else super()._get_portal_return_action()
        )

    def _get_product_catalog_default_prices(self, products, **kwargs) -> dict:
        extra = (
            {**kwargs, "start_date": self.rental_start_date, "end_date": self.rental_return_date}
            if self.is_rental_order
            else kwargs
        )
        return super()._get_product_catalog_default_prices(products, **extra)

    def _update_order_line_info(self, product_id, quantity, **kwargs):
        if quantity and not self.is_rental_order:
            variant = self.env["product.product"].browse(product_id)
            if variant.rent_periodicity:
                begin_dt, finish_dt = variant.product_tmpl_id._get_default_rental_dates(
                    tz=self.env.user.tz
                )
                self.with_context(skip_rental_recompute=True).write(
                    {"rental_start_date": begin_dt, "rental_return_date": finish_dt}
                )
        return super()._update_order_line_info(product_id, quantity, **kwargs)
