# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from datetime import UTC, datetime, timedelta

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools.misc import format_amount

from .periodicity import (
    PERIODICITY_CHOICES,
    apply_clock_hour,
    coerce_datetime,
    count_billing_periods,
    format_period_span,
    localized_unit_label,
    resolve_zone,
    snap_working_moment,
)


class RentingProductTemplate(models.Model):
    _inherit = "product.template"

    rent_periodicity = fields.Selection(
        selection=PERIODICITY_CHOICES,
        string="Periodicity",
        help="Enable renting on this product and pick the unit used to calculate rental rates.",
    )
    pickup_time = fields.Float(
        string="Pickup",
        default=0.0,
        help="Default collection clock hour (24-hour scale) for non-hourly rentals.",
    )
    return_time = fields.Float(
        string="Return",
        default=0.0,
        help="Default return clock hour (24-hour scale) for non-hourly rentals.",
    )
    qty_in_rent = fields.Float(
        string="In Rental",
        compute="_compute_qty_in_rent",
    )
    display_price = fields.Char(
        string="Rental Rate",
        compute="_compute_display_price",
    )

    _check_24h_pickup_and_return_time = models.Constraint(
        "CHECK(pickup_time >= 0 AND pickup_time < 24 AND return_time >= 0 AND return_time < 24)",
        "Pickup and return hours must fall within the 00:00 to 23:59 range.",
    )
    _check_pickup_return_time_nights = models.Constraint(
        "CHECK(rent_periodicity IS DISTINCT FROM 'nights' OR pickup_time >= return_time)",
        "For nightly rentals, the pickup hour cannot be earlier than the return hour.",
    )

    @api.constrains("type", "rent_periodicity", "combo_ids")
    def _check_rental_combo_ids(self) -> None:
        for tmpl in self:
            if tmpl.type != "combo" or not tmpl.rent_periodicity:
                continue
            child_items = tmpl.combo_ids.mapped("combo_item_ids.product_id")
            expected = tmpl.rent_periodicity
            mismatch = child_items.filtered(
                lambda prod, unit=expected: prod.rent_periodicity != unit
            )
            if mismatch:
                raise ValidationError(
                    self.env._(
                        "Every item belonging to rental combo '%(combo)s' must share its "
                        "billing periodicity (%(unit)s).",
                        combo=tmpl.display_name,
                        unit=localized_unit_label(self.env, tmpl.rent_periodicity, plural=True),
                    )
                )

    @api.onchange("rent_periodicity")
    def _onchange_rent_periodicity(self) -> None:
        for tmpl in self:
            unit = tmpl.rent_periodicity
            if unit == "nights" and tmpl.pickup_time < tmpl.return_time:
                tmpl.pickup_time, tmpl.return_time = tmpl.return_time, tmpl.pickup_time
            elif unit in ("days", "weeks") and tmpl.pickup_time > tmpl.return_time:
                tmpl.pickup_time, tmpl.return_time = tmpl.return_time, tmpl.pickup_time

    @api.depends("rent_periodicity", "product_variant_ids.qty_in_rent")
    def _compute_qty_in_rent(self) -> None:
        for tmpl in self:
            if not tmpl.rent_periodicity:
                tmpl.qty_in_rent = 0.0
            else:
                tmpl.qty_in_rent = sum(tmpl.product_variant_ids.mapped("qty_in_rent"))

    @api.depends("list_price", "currency_id", "rent_periodicity")
    def _compute_display_price(self) -> None:
        for tmpl in self:
            if not tmpl.rent_periodicity:
                tmpl.display_price = ""
                continue
            unit_text = localized_unit_label(self.env, tmpl.rent_periodicity, plural=False)
            formatted = format_amount(self.env, tmpl.list_price, tmpl.currency_id)
            tmpl.display_price = f"{formatted} / {unit_text}"

    @api.depends_context("show_rental_tag")
    def _compute_display_name(self) -> None:
        super()._compute_display_name()
        if not self.env.context.get("show_rental_tag"):
            return
        tag = self.env._("Rental")
        for tmpl in self:
            if tmpl.rent_periodicity and tmpl.display_name:
                tmpl.display_name = f"{tmpl.display_name} ({tag})"

    @api.model
    def _get_incompatible_types(self) -> list[str]:
        return ["rent_periodicity", *super()._get_incompatible_types()]

    def _has_multiple_uoms(self) -> bool:
        if any(tmpl.rent_periodicity for tmpl in self):
            return False
        return super()._has_multiple_uoms()

    def _get_rental_period_count(self, start_dt: datetime, end_dt: datetime) -> int:
        self.ensure_one()
        return count_billing_periods(self.rent_periodicity, start_dt, end_dt)

    def _default_span_delta(self) -> timedelta:
        same_day = self.pickup_time < self.return_time
        unit = self.rent_periodicity
        if unit == "days":
            return timedelta(days=0 if same_day else 1)
        if unit == "nights":
            return timedelta(days=1)
        if unit == "weeks":
            return timedelta(days=6 if same_day else 7)
        return timedelta(hours=1)

    def _get_default_rental_dates(self, tz: str | None = None) -> tuple[datetime, datetime]:
        """Compute naive UTC default pickup and return datetimes on the company calendar."""
        self.ensure_one()
        zone = resolve_zone(tz or self.env.user.tz)
        calendar = (
            self.env.company.rental_resource_calendar_id
            or self.env.company.resource_calendar_id
        )
        base_local = (
            fields.Datetime.now()
            .replace(minute=0, second=0, microsecond=0, tzinfo=UTC)
            .astimezone(zone)
        )
        hourly = not self.rent_periodicity or self.rent_periodicity == "hours"
        initial_probe = base_local + (timedelta(hours=1) if hourly else timedelta(days=1))
        snapped_start = snap_working_moment(calendar, initial_probe)
        if hourly:
            start_local = snapped_start
            end_local = snap_working_moment(calendar, start_local + timedelta(hours=1))
        else:
            start_local = apply_clock_hour(snapped_start, self.pickup_time)
            span = self._default_span_delta()
            if span == timedelta(0):
                end_local = apply_clock_hour(start_local, self.return_time)
            else:
                end_probe = apply_clock_hour(start_local + span, self.return_time)
                snapped_end = snap_working_moment(calendar, end_probe)
                end_local = apply_clock_hour(snapped_end, self.return_time)
            if end_local <= start_local:
                next_probe = apply_clock_hour(
                    start_local + timedelta(days=1), self.return_time
                )
                end_local = apply_clock_hour(
                    snap_working_moment(calendar, next_probe), self.return_time
                )
        return (
            start_local.astimezone(UTC).replace(tzinfo=None),
            end_local.astimezone(UTC).replace(tzinfo=None),
        )

    @api.model
    def _get_additional_configurator_data(
        self,
        product_or_template,
        date,
        currency,
        pricelist,
        *,
        uom=None,
        **kwargs,
    ) -> dict:
        payload = super()._get_additional_configurator_data(
            product_or_template,
            date,
            currency,
            pricelist,
            uom=uom,
            **kwargs,
        )
        unit = product_or_template.rent_periodicity
        start_dt = coerce_datetime(kwargs.get("start_date") or self.env.context.get("start_date"))
        end_dt = coerce_datetime(kwargs.get("end_date") or self.env.context.get("end_date"))
        if unit and start_dt and end_dt and start_dt < end_dt:
            payload["price_info"] = f"/ {format_period_span(self.env, unit, start_dt, end_dt)}"
        return payload

    def action_view_rentals(self) -> dict:
        return self.product_variant_ids.action_view_rentals()
