# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import math
from datetime import UTC, timedelta

from odoo import Command, api, fields, models
from odoo.fields import Domain
from odoo.tools.float_utils import float_compare

from .periodicity import coerce_datetime, resolve_zone

RENTAL_ORDER_STATES = [
    ("draft", "Quotation"),
    ("sent", "Quotation Sent"),
    ("pickup", "Reserved"),
    ("return", "Pickedup"),
    ("returned", "Returned"),
    ("cancel", "Cancelled"),
]

GANTT_LINE_DEFAULT_KEYS = ("product_id", "product_uom_qty", "product_uom_id")


def _is_truthy_domain_match(operator: str, value) -> bool:
    if operator in ("in", "not in"):
        matched = True in value and False not in value
    else:
        matched = bool(value)
    return not matched if operator in ("!=", "not in") else matched


def _extract_product_unit_precision(env) -> int:
    return env["decimal.precision"].precision_get("Product Unit")


def _build_handover_wizard_action(
    env, title: str, order_id: int, mode: str, line_ids: list[int]
) -> dict:
    return {
        "type": "ir.actions.act_window",
        "name": title,
        "res_model": "rental.order.wizard",
        "view_mode": "form",
        "views": [(False, "form")],
        "target": "new",
        "context": {
            "order_line_ids": line_ids,
            "default_order_id": order_id,
            "default_status": mode,
        },
    }


class RentingSaleOrder(models.Model):
    _inherit = "sale.order"

    rental_start_date = fields.Datetime(
        string="Rental Start Date",
        tracking=True,
    )
    rental_return_date = fields.Datetime(
        string="Rental Return Date",
        tracking=True,
    )
    is_rental_order = fields.Boolean(
        string="Is Rental Order",
        compute="_compute_is_rental_order",
        search="_search_is_rental_order",
    )
    has_rentable_lines = fields.Boolean(
        string="Contains Rentable Products",
        compute="_compute_has_rentable_lines",
    )
    has_returned_lines = fields.Boolean(
        string="Contains Returned Units",
        compute="_compute_has_returned_lines",
    )
    duration_days = fields.Integer(
        string="Duration in Days",
        compute="_compute_rental_duration",
    )
    remaining_hours = fields.Integer(
        string="Remaining Hours",
        compute="_compute_rental_duration",
    )
    rental_status = fields.Selection(
        selection=RENTAL_ORDER_STATES,
        string="Rental Status",
        compute="_compute_rental_status",
        store=True,
    )
    next_action_date = fields.Datetime(
        string="Next Action",
        compute="_compute_rental_status",
        store=True,
    )
    has_pickable_lines = fields.Boolean(
        string="Has Lines to Pick Up",
        compute="_compute_handover_flags",
    )
    has_returnable_lines = fields.Boolean(
        string="Has Lines to Return",
        compute="_compute_handover_flags",
    )
    is_late = fields.Boolean(
        string="Overdue Rental",
        compute="_compute_is_late",
        search="_search_is_late",
    )

    _rental_period_coherence = models.Constraint(
        "CHECK(rental_start_date IS NULL OR rental_return_date IS NULL "
        "OR rental_start_date < rental_return_date)",
        "The rental pickup date must be strictly earlier than the return date.",
    )

    @api.model
    def default_get(self, fields_list) -> dict:
        defaults = super().default_get(fields_list)
        if not self.env.context.get("convert_default_order_line_values"):
            return defaults
        ctx = self.env.context
        partner_id = ctx.get("default_order_partner_id") or ctx.get("default_partner_id")
        if partner_id and "partner_id" in fields_list and not defaults.get("partner_id"):
            defaults["partner_id"] = partner_id
        raw_start = coerce_datetime(
            ctx.get("default_start_date") or ctx.get("default_reservation_begin")
        )
        raw_stop = coerce_datetime(ctx.get("default_return_date"))
        if raw_start and raw_stop:
            if raw_stop <= raw_start:
                raw_stop = raw_start + timedelta(days=1)
            if "rental_start_date" in fields_list:
                defaults["rental_start_date"] = raw_start
            if "rental_return_date" in fields_list:
                defaults["rental_return_date"] = raw_stop
        line_seed = {
            key: ctx[f"default_{key}"]
            for key in GANTT_LINE_DEFAULT_KEYS
            if ctx.get(f"default_{key}")
        }
        if line_seed and "order_line" in fields_list:
            line_seed.setdefault("product_uom_qty", 1.0)
            defaults.setdefault("order_line", []).append(Command.create(line_seed))
        return defaults

    @api.depends("rental_start_date", "rental_return_date")
    def _compute_is_rental_order(self) -> None:
        for order in self:
            order.is_rental_order = bool(order.rental_start_date and order.rental_return_date)

    @api.model
    def _search_is_rental_order(self, operator: str, value) -> Domain:
        if operator in ("in", "not in") and set(value) == {True, False}:
            return Domain(operator == "in")
        if _is_truthy_domain_match(operator, value):
            return Domain("rental_start_date", "!=", False) & Domain(
                "rental_return_date", "!=", False
            )
        return Domain("rental_start_date", "=", False) | Domain("rental_return_date", "=", False)

    @api.depends("order_line.is_product_rentable")
    def _compute_has_rentable_lines(self) -> None:
        for order in self:
            order.has_rentable_lines = any(line.is_product_rentable for line in order.order_line)

    @api.depends("order_line.qty_returned")
    def _compute_has_returned_lines(self) -> None:
        precision = _extract_product_unit_precision(self.env)
        for order in self:
            order.has_returned_lines = any(
                float_compare(line.qty_returned, 0.0, precision_digits=precision) > 0
                for line in order.order_line
            )

    @api.depends("rental_start_date", "rental_return_date")
    def _compute_rental_duration(self) -> None:
        for order in self:
            if not order.rental_start_date or not order.rental_return_date:
                order.duration_days = 0
                order.remaining_hours = 0
                continue
            delta = order.rental_return_date - order.rental_start_date
            if delta.total_seconds() <= 0:
                order.duration_days = 0
                order.remaining_hours = 0
                continue
            order.duration_days = delta.days
            order.remaining_hours = math.ceil(delta.seconds / 3600)

    def _active_handover_lines(self):
        return self.order_line.filtered(
            lambda line: line.is_rental and not line.display_type and line.product_type != "combo"
        )

    @api.depends(
        "state",
        "rental_start_date",
        "rental_return_date",
        "order_line.is_rental",
        "order_line.product_type",
        "order_line.product_uom_qty",
        "order_line.qty_delivered",
        "order_line.qty_returned",
    )
    def _compute_handover_flags(self) -> None:
        precision = _extract_product_unit_precision(self.env)
        for order in self:
            if order.state != "sale" or not order.is_rental_order:
                order.has_pickable_lines = False
                order.has_returnable_lines = False
                continue
            lines = order._active_handover_lines()
            order.has_pickable_lines = any(
                float_compare(line.qty_delivered, line.product_uom_qty, precision_digits=precision)
                < 0
                for line in lines
            )
            order.has_returnable_lines = any(
                float_compare(line.qty_returned, line.qty_delivered, precision_digits=precision)
                < 0
                for line in lines
            )

    @api.depends(
        "state",
        "rental_start_date",
        "rental_return_date",
        "order_line.is_rental",
        "order_line.product_type",
        "order_line.product_uom_qty",
        "order_line.qty_delivered",
        "order_line.qty_returned",
    )
    def _compute_rental_status(self) -> None:
        for order in self:
            if not order.rental_start_date or not order.rental_return_date:
                order.rental_status = False
                order.next_action_date = False
            elif order.state != "sale":
                order.rental_status = order.state
                order.next_action_date = False
            elif order.has_returnable_lines:
                order.rental_status = "return"
                order.next_action_date = order.rental_return_date
            elif order.has_pickable_lines:
                order.rental_status = "pickup"
                order.next_action_date = order.rental_start_date
            else:
                order.rental_status = "returned"
                order.next_action_date = False

    @api.depends("rental_status", "next_action_date")
    def _compute_is_late(self) -> None:
        now = fields.Datetime.now()
        for order in self:
            order.is_late = bool(
                order.rental_status in ("pickup", "return")
                and order.next_action_date
                and order.next_action_date < now
            )

    @api.model
    def _search_is_late(self, operator: str, value) -> Domain:
        if operator in ("in", "not in") and set(value) == {True, False}:
            return Domain(operator == "in")
        now = fields.Datetime.now()
        late_dom = Domain("rental_status", "in", ["pickup", "return"]) & Domain(
            "next_action_date", "<", now
        )
        return late_dom if _is_truthy_domain_match(operator, value) else ~late_dom

    def _refresh_rental_lines_pricing(self) -> None:
        for order in self:
            if not order.is_rental_order:
                continue
            rental_lines = order.order_line.filtered(
                lambda line: line.is_product_rentable and not line.display_type
            )
            if not rental_lines:
                continue
            rental_lines._compute_is_rental()
            rental_lines._compute_name()
            order.with_context(rental_recompute_price=True)._recompute_prices()

    @api.onchange("rental_start_date", "rental_return_date")
    def _onchange_rental_dates(self) -> None:
        has_start = bool(self.rental_start_date)
        has_end = bool(self.rental_return_date)
        if has_start != has_end:
            return
        if has_start and has_end:
            if self.rental_start_date >= self.rental_return_date:
                return
            self._refresh_rental_lines_pricing()
        else:
            rentable_lines = self.order_line.filtered(lambda line: line.is_product_rentable)
            if rentable_lines:
                rentable_lines._compute_is_rental()
                rentable_lines._compute_name()

    @api.onchange("has_rentable_lines")
    def _onchange_has_rentable_lines(self) -> None:
        if not self.has_rentable_lines or self.rental_start_date or self.rental_return_date:
            return
        first_rentable = self.order_line.filtered("is_product_rentable")[:1]
        if not first_rentable:
            return
        start_dt, end_dt = first_rentable.product_template_id._get_default_rental_dates(
            tz=self.env.user.tz
        )
        self.rental_start_date = start_dt
        self.rental_return_date = end_dt
        self._refresh_rental_lines_pricing()

    def write(self, vals: dict) -> bool:
        date_keys_present = "rental_start_date" in vals or "rental_return_date" in vals
        track_recompute = date_keys_present and not self.env.context.get("skip_rental_recompute")
        before = (
            {order.id: (order.rental_start_date, order.rental_return_date) for order in self}
            if track_recompute
            else {}
        )
        updated = super().write(vals)
        if track_recompute:
            changed_drafts = self.filtered(
                lambda order: order.state in ("draft", "sent")
                and order.is_rental_order
                and (order.rental_start_date, order.rental_return_date) != before.get(order.id)
            )
            if changed_drafts:
                changed_drafts._refresh_rental_lines_pricing()
        return updated

    def _get_update_prices_lines(self):
        lines = super()._get_update_prices_lines()
        if self.env.context.get("rental_recompute_price"):
            return lines.filtered("is_rental")
        return lines

    def action_open_pickup(self) -> dict:
        self.ensure_one()
        precision = _extract_product_unit_precision(self.env)
        pending = self._active_handover_lines().filtered(
            lambda line: float_compare(
                line.product_uom_qty, line.qty_delivered, precision_digits=precision
            )
            > 0
        )
        return _build_handover_wizard_action(
            self.env,
            self.env._("Validate a pickup"),
            self.id,
            "pickup",
            pending.ids,
        )

    def action_open_return(self) -> dict:
        self.ensure_one()
        precision = _extract_product_unit_precision(self.env)
        outstanding = self._active_handover_lines().filtered(
            lambda line: float_compare(
                line.qty_delivered, line.qty_returned, precision_digits=precision
            )
            > 0
        )
        return _build_handover_wizard_action(
            self.env,
            self.env._("Validate a return"),
            self.id,
            "return",
            outstanding.ids,
        )

    @api.model
    def retrieve_rental_dashboard(self) -> dict:
        now_utc = fields.Datetime.now()
        zone = resolve_zone(self.env.user.tz)
        local_midnight = (
            now_utc.replace(tzinfo=UTC)
            .astimezone(zone)
            .replace(hour=0, minute=0, second=0, microsecond=0)
        )
        day_start = local_midnight.astimezone(UTC).replace(tzinfo=None)
        day_end = (local_midnight + timedelta(days=1)).astimezone(UTC).replace(tzinfo=None)
        late_cutoff = now_utc + timedelta(hours=1)
        base_dom = Domain("rental_start_date", "!=", False) & Domain(
            "rental_return_date", "!=", False
        )
        return {
            "today": self.search_count(
                base_dom
                & Domain("next_action_date", ">=", day_start)
                & Domain("next_action_date", "<", day_end)
            ),
            "pickups": self.search_count(base_dom & Domain("rental_status", "=", "pickup")),
            "returns": self.search_count(base_dom & Domain("rental_status", "=", "return")),
            "late": self.search_count(
                base_dom
                & Domain("rental_status", "in", ["pickup", "return"])
                & Domain("next_action_date", "<", late_cutoff)
            ),
            "to_confirm": self.search_count(
                base_dom & Domain("rental_status", "in", ["draft", "sent"])
            ),
            "to_invoice": self.search_count(
                base_dom & Domain("invoice_status", "=", "to invoice")
            ),
        }

    def _get_portal_return_action(self) -> dict:
        self.ensure_one()
        if self.is_rental_order:
            return self.env.ref("sale_renting.rental_order_action")
        return super()._get_portal_return_action()

    def _get_product_catalog_default_prices(self, products, **kwargs) -> dict:
        if self.is_rental_order:
            kwargs = {
                **kwargs,
                "start_date": self.rental_start_date,
                "end_date": self.rental_return_date,
            }
        return super()._get_product_catalog_default_prices(products, **kwargs)

    def _update_order_line_info(self, product_id, quantity, **kwargs):
        if not self.is_rental_order and quantity:
            product = self.env["product.product"].browse(product_id)
            if product.rent_periodicity:
                start_dt, end_dt = product.product_tmpl_id._get_default_rental_dates(
                    tz=self.env.user.tz
                )
                self.with_context(skip_rental_recompute=True).write(
                    {"rental_start_date": start_dt, "rental_return_date": end_dt}
                )
        return super()._update_order_line_info(product_id, quantity, **kwargs)
