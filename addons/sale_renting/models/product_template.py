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


def _strip_tz_as_utc(moment: datetime) -> datetime:
    return moment.astimezone(UTC).replace(tzinfo=None)


class RentingProductTemplate(models.Model):
    _inherit = "product.template"

    rent_periodicity = fields.Selection(
        help="Enable renting on this product and pick the unit used to calculate rental rates.",
        string="Periodicity",
        selection=PERIODICITY_CHOICES,
    )
    pickup_time = fields.Float(
        help="Default collection clock hour (24-hour scale) for non-hourly rentals.",
        default=0.0,
        string="Pickup",
    )
    return_time = fields.Float(
        help="Default return clock hour (24-hour scale) for non-hourly rentals.",
        default=0.0,
        string="Return",
    )
    qty_in_rent = fields.Float(
        compute="_compute_qty_in_rent",
        string="In Rental",
    )
    display_price = fields.Char(
        compute="_compute_display_price",
        string="Rental Rate",
    )

    _check_24h_pickup_and_return_time = models.Constraint(
        "CHECK(pickup_time >= 0 AND pickup_time < 24 AND return_time >= 0 AND return_time < 24)",
        "Pickup and return hours must fall within the 00:00 to 23:59 range.",
    )
    _check_pickup_return_time_nights = models.Constraint(
        "CHECK(rent_periodicity IS DISTINCT FROM 'nights' OR pickup_time >= return_time)",
        "For nightly rentals, the pickup hour cannot be earlier than the return hour.",
    )

    @api.constrains("combo_ids", "rent_periodicity", "type")
    def _check_rental_combo_ids(self) -> None:
        for item in self.filtered(lambda r: r.type == "combo" and r.rent_periodicity):
            unit = item.rent_periodicity
            members = item.combo_ids.mapped("combo_item_ids.product_id")
            if members.filtered(lambda prod, expected=unit: prod.rent_periodicity != expected):
                raise ValidationError(
                    self.env._(
                        "Every item belonging to rental combo '%(combo)s' must share its "
                        "billing periodicity (%(unit)s).",
                        combo=item.display_name,
                        unit=localized_unit_label(self.env, unit, plural=True),
                    )
                )

    @api.onchange("rent_periodicity")
    def _onchange_rent_periodicity(self) -> None:
        for item in self:
            unit = item.rent_periodicity
            invert_night = unit == "nights" and item.pickup_time < item.return_time
            invert_day = unit in ("days", "weeks") and item.pickup_time > item.return_time
            if invert_night or invert_day:
                item.pickup_time, item.return_time = item.return_time, item.pickup_time

    @api.depends("product_variant_ids.qty_in_rent", "rent_periodicity")
    def _compute_qty_in_rent(self) -> None:
        for item in self:
            item.qty_in_rent = (
                sum(item.product_variant_ids.mapped("qty_in_rent"))
                if item.rent_periodicity
                else 0.0
            )

    @api.depends("rent_periodicity", "currency_id", "list_price")
    def _compute_display_price(self) -> None:
        for item in self:
            if not item.rent_periodicity:
                item.display_price = ""
                continue
            suffix = localized_unit_label(self.env, item.rent_periodicity, plural=False)
            price_str = format_amount(self.env, item.list_price, item.currency_id)
            item.display_price = f"{price_str} / {suffix}"

    @api.depends_context("show_rental_tag")
    def _compute_display_name(self) -> None:
        super()._compute_display_name()
        if not self.env.context.get("show_rental_tag"):
            return
        badge = self.env._("Rental")
        for item in self.filtered(lambda r: r.rent_periodicity and r.display_name):
            item.display_name = f"{item.display_name} ({badge})"

    @api.model
    def _get_incompatible_types(self) -> list[str]:
        return ["rent_periodicity", *super()._get_incompatible_types()]

    def _has_multiple_uoms(self) -> bool:
        return False if any(self.mapped("rent_periodicity")) else super()._has_multiple_uoms()

    def _get_rental_period_count(self, start_dt: datetime, end_dt: datetime) -> int:
        self.ensure_one()
        return count_billing_periods(self.rent_periodicity, start_dt, end_dt)

    def _get_number_of_periods(self, start_dt: datetime, end_dt: datetime) -> int:
        return self._get_rental_period_count(start_dt, end_dt)

    def _get_rent_periodicity_label(self, plural: bool = False) -> str:
        self.ensure_one()
        return localized_unit_label(self.env, self.rent_periodicity, plural=plural)

    def _default_span_delta(self) -> timedelta:
        intra_day = self.pickup_time < self.return_time
        spans = {
            "days": timedelta(days=0 if intra_day else 1),
            "nights": timedelta(days=1),
            "weeks": timedelta(days=6 if intra_day else 7),
        }
        return spans.get(self.rent_periodicity, timedelta(hours=1))

    def _get_default_end_delta(self) -> timedelta:
        self.ensure_one()
        return self._default_span_delta()

    def _get_default_rental_dates(self, tz: str | None = None) -> tuple[datetime, datetime]:
        """Compute naive UTC default pickup and return datetimes on the company calendar."""
        self.ensure_one()
        zone = resolve_zone(tz or self.env.user.tz)
        company = self.env.company.sudo()
        cal = company.rental_resource_calendar_id or company.resource_calendar_id
        anchor = (
            fields.Datetime.now()
            .replace(minute=0, second=0, microsecond=0, tzinfo=UTC)
            .astimezone(zone)
        )
        offset = self._get_default_end_delta()
        if not self.rent_periodicity or self.rent_periodicity == "hours":
            begin_loc = snap_working_moment(cal, anchor + timedelta(hours=1))
            end_loc = snap_working_moment(cal, begin_loc + offset)
            return _strip_tz_as_utc(begin_loc), _strip_tz_as_utc(end_loc)
        begin_loc = apply_clock_hour(
            snap_working_moment(cal, anchor + timedelta(days=1)), self.pickup_time
        )
        if offset == timedelta(0):
            end_loc = apply_clock_hour(begin_loc, self.return_time)
        else:
            candidate = apply_clock_hour(begin_loc + offset, self.return_time)
            end_loc = apply_clock_hour(snap_working_moment(cal, candidate), self.return_time)
        if end_loc <= begin_loc:
            fallback = apply_clock_hour(begin_loc + timedelta(days=1), self.return_time)
            end_loc = apply_clock_hour(snap_working_moment(cal, fallback), self.return_time)
        return _strip_tz_as_utc(begin_loc), _strip_tz_as_utc(end_loc)

    @api.model
    def _get_additional_configurator_data(
        self, product_or_template, date, currency, pricelist, *, uom=None, **extra_opts
    ) -> dict:
        data = super()._get_additional_configurator_data(
            product_or_template, date, currency, pricelist, uom=uom, **extra_opts
        )
        ctx = self.env.context
        begin_dt = coerce_datetime(extra_opts.get("start_date") or ctx.get("start_date"))
        finish_dt = coerce_datetime(extra_opts.get("end_date") or ctx.get("end_date"))
        unit = product_or_template.rent_periodicity
        if unit and begin_dt and finish_dt and begin_dt < finish_dt:
            data["price_info"] = f"/ {format_period_span(self.env, unit, begin_dt, finish_dt)}"
        return data

    def action_view_rentals(self) -> dict:
        return self.product_variant_ids.action_view_rentals()
