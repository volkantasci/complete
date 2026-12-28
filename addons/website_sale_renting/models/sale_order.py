# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import math
from datetime import UTC, datetime, time, timedelta

from odoo import fields, models
from odoo.addons.sale_renting.models.periodicity import (
    PERIOD_SECONDS,
    apply_clock_hour,
    coerce_datetime,
    resolve_zone,
)
from odoo.exceptions import UserError
from odoo.http import request

from .date_helpers import PAST_PICKUP_GRACE_MINUTES, parse_rental_datetime


class SaleOrderWebsiteRenting(models.Model):
    _inherit = "sale.order"

    def _get_tzinfo(self):
        if self and self[:1].website_id.tz:
            return resolve_zone(self[:1].website_id.tz)
        ctx_site_id = self.env.context.get("website_id")
        if ctx_site_id:
            site = self.env["website"].browse(ctx_site_id)
            if site.tz:
                return resolve_zone(site.tz)
        if request and getattr(request, "is_frontend", False) and self.env.website.tz:
            return resolve_zone(self.env.website.tz)
        return super()._get_tzinfo()

    def _get_default_rental_dates(self, product_tmpl, start_date=None, end_date=None, website=None):
        tz_name = (
            (website.tz if website else None)
            or (self[:1].website_id.tz if self else None)
            or str(self._get_tzinfo())
        )
        arg_start = parse_rental_datetime(start_date, tz_name, is_end=False)
        arg_end = parse_rental_datetime(end_date, tz_name, is_end=True)
        if arg_start and arg_end:
            return arg_start, arg_end
        if self and self[:1].is_rental_order:
            head = self[:1]
            return head.rental_start_date, head.rental_return_date
        ctx_start = parse_rental_datetime(self.env.context.get("start_date"), tz_name, is_end=False)
        ctx_end = parse_rental_datetime(self.env.context.get("end_date"), tz_name, is_end=True)
        if ctx_start and ctx_end:
            return ctx_start, ctx_end
        return product_tmpl._get_default_rental_dates(tz=tz_name)

    def _rentable_cart_lines(self):
        return self.order_line.filtered(
            lambda ln: not ln.display_type and ln.product_id and ln.product_id.rent_periodicity
        )

    def _is_renting_possible_in_hours(self) -> bool:
        self.ensure_one()
        lines = self._rentable_cart_lines()
        return bool(lines) and all(ln.product_id.rent_periodicity == "hours" for ln in lines)

    def _get_rental_lines_below_minimum_qty(self):
        self.ensure_one()
        if not (self.rental_start_date and self.rental_return_date):
            return self.env["sale.order.line"]
        short = self.env["sale.order.line"]
        for line in self._rentable_cart_lines():
            min_qty = line.product_id.minimum_quantity or 0
            if min_qty <= 1:
                continue
            periods = line.product_id.product_tmpl_id._get_number_of_periods(
                self.rental_start_date, self.rental_return_date
            )
            if periods * (line.product_uom_qty or 0.0) < min_qty:
                short |= line
        return short

    def _get_minimum_rental_duration(self) -> int:
        """Return the minimum extra rental duration in seconds (R44).

        A quantity below the product minimum needs ceil(min_qty / qty) - 1
        extra periods; the maximum over the cart lines wins.
        """
        self.ensure_one()
        required_seconds = 0
        for line in self._rentable_cart_lines():
            min_qty = line.product_id.minimum_quantity or 0
            if min_qty <= 1:
                continue
            unit_sec = PERIOD_SECONDS.get(line.product_id.rent_periodicity, 0)
            qty = max(line.product_uom_qty or 1.0, 1.0)
            extra_periods = max(math.ceil(min_qty / qty) - 1, 0)
            required_seconds = max(required_seconds, extra_periods * unit_sec)
        return int(required_seconds)

    def _get_remaining_minimum_qty(self, product, exclude_line=None, uom=None):
        if not product.rent_periodicity:
            return super()._get_remaining_minimum_qty(product, exclude_line=exclude_line, uom=uom)
        min_qty = product.minimum_quantity or 0
        if min_qty <= 1:
            return 0
        start_dt = (
            self.rental_start_date
            if self and self.is_rental_order
            else coerce_datetime(self.env.context.get("start_date"))
        )
        end_dt = (
            self.rental_return_date
            if self and self.is_rental_order
            else coerce_datetime(self.env.context.get("end_date"))
        )
        periods = (
            product.product_tmpl_id._get_number_of_periods(start_dt, end_dt)
            if (start_dt and end_dt and end_dt > start_dt)
            else 1
        )
        needed = math.ceil(min_qty / max(periods, 1))
        in_cart = self._get_cart_qty(product.id, exclude_line=exclude_line) if self else 0.0
        return max(int(math.ceil(needed - in_cart)), 0)

    def _moment_matches_rental_calendar(
        self, calendar, moment_utc: datetime, *, check_hours: bool
    ) -> bool:
        zone = self._get_tzinfo()
        aware_utc = moment_utc.replace(tzinfo=UTC)
        local_dt = aware_utc.astimezone(zone)
        day_open = datetime.combine(local_dt.date(), time(0, 0, 0), tzinfo=zone).astimezone(UTC)
        day_close = day_open + timedelta(days=1)
        intervals = calendar._work_intervals_batch(day_open, day_close).get(False)
        if not intervals:
            return False
        if not check_hours:
            return True
        return any(iv_start <= aware_utc <= iv_stop for iv_start, iv_stop, _meta in intervals)

    def _get_rental_dates_error_message(self) -> str:
        self.ensure_one()
        if not self.rental_start_date or not self.rental_return_date:
            return self.env._(
                "Select both pickup and return dates before continuing with rental items."
            )
        if self.rental_return_date <= self.rental_start_date:
            return self.env._("Choose a return date and time strictly after pickup.")
        short_lines = self._get_rental_lines_below_minimum_qty()
        if short_lines:
            names = ", ".join(dict.fromkeys(short_lines.mapped("product_id.display_name")))
            return self.env._(
                "The rental period selected is too short for the ordered quantity of: %(items)s.",
                items=names,
            )
        earliest_allowed = fields.Datetime.now() - timedelta(minutes=PAST_PICKUP_GRACE_MINUTES)
        if self.rental_start_date < earliest_allowed:
            return self.env._(
                "The selected rental pickup time has passed. Update your cart period to continue."
            )
        calendar = self.company_id.sudo().rental_resource_calendar_id
        if calendar:
            hourly = self._is_renting_possible_in_hours()
            start_ok = self._moment_matches_rental_calendar(
                calendar, self.rental_start_date, check_hours=hourly
            )
            end_ok = self._moment_matches_rental_calendar(
                calendar, self.rental_return_date, check_hours=hourly
            )
            if not start_ok and not end_ok:
                return self.env._(
                    "Both pickup and return fall outside operating schedule. Pick open dates."
                )
            if not start_ok:
                return self.env._("The selected pickup falls outside our operating schedule.")
            if not end_ok:
                return self.env._("The selected return falls outside our operating schedule.")
        return ""

    def _is_cart_ready_for_checkout(self):
        self.ensure_one()
        if self.is_rental_order or self.has_rentable_lines:
            problem = self._get_rental_dates_error_message()
            if problem:
                self._add_blocking_alert(problem)
                return False
        return super()._is_cart_ready_for_checkout()

    def _snap_non_hourly_dates(self, product_tmpl, start_dt: datetime, end_dt: datetime):
        if product_tmpl.rent_periodicity == "hours" or not self.website_id.tz:
            return start_dt, end_dt
        zone = resolve_zone(self.website_id.tz)
        local_start = apply_clock_hour(
            start_dt.replace(tzinfo=UTC).astimezone(zone), product_tmpl.pickup_time
        )
        local_end = apply_clock_hour(
            end_dt.replace(tzinfo=UTC).astimezone(zone), product_tmpl.return_time
        )
        return (
            local_start.astimezone(UTC).replace(tzinfo=None),
            local_end.astimezone(UTC).replace(tzinfo=None),
        )

    def _cart_add(self, product_id, quantity=1.0, uom_id=None, **kwargs):
        raw_start = kwargs.pop("start_date", None)
        raw_end = kwargs.pop("end_date", None)
        variant = self.env["product.product"].browse(product_id).exists()
        if not (variant and variant.rent_periodicity):
            return super()._cart_add(product_id, quantity=quantity, uom_id=uom_id, **kwargs)
        tz_name = self.website_id.tz or str(self._get_tzinfo())
        explicit_start = parse_rental_datetime(raw_start, tz_name, is_end=False)
        explicit_end = parse_rental_datetime(raw_end, tz_name, is_end=True)
        if explicit_start and explicit_end:
            explicit_start, explicit_end = self._snap_non_hourly_dates(
                variant.product_tmpl_id, explicit_start, explicit_end
            )
            if self.is_rental_order and (
                explicit_start != self.rental_start_date or explicit_end != self.rental_return_date
            ):
                raise UserError(
                    self.env._(
                        "Rental products in the same cart must use one shared period. "
                        "Adjust the pickup or return dates on the cart page."
                    )
                )
        start_dt, end_dt = self._get_default_rental_dates(
            variant.product_tmpl_id, start_date=explicit_start, end_date=explicit_end
        )
        if not start_dt or not end_dt or end_dt <= start_dt:
            raise UserError(
                self.env._("Return date and time must occur after pickup date and time.")
            )
        if not self.is_rental_order:
            self.with_context(skip_rental_recompute=True).write(
                {"rental_start_date": start_dt, "rental_return_date": end_dt}
            )
        scoped = self.with_context(
            start_date=self.rental_start_date, end_date=self.rental_return_date
        )
        return super(SaleOrderWebsiteRenting, scoped)._cart_add(
            product_id, quantity=quantity, uom_id=uom_id, **kwargs
        )

    def _verify_cart_after_update(self):
        super()._verify_cart_after_update()
        if self.is_rental_order and not self._rentable_cart_lines():
            self.with_context(skip_rental_recompute=True).write(
                {"rental_start_date": False, "rental_return_date": False}
            )

    def _cart_update_renting_period(self, start_date, end_date) -> str:
        self.ensure_one()
        tz_name = self.website_id.tz or str(self._get_tzinfo())
        prev_start, prev_end = self.rental_start_date, self.rental_return_date
        start_clock = None
        end_clock = None
        if prev_start and prev_end and not self._is_renting_possible_in_hours():
            loc_prev_start = self._to_order_tz(prev_start)
            loc_prev_end = self._to_order_tz(prev_end)
            start_clock = (loc_prev_start.hour, loc_prev_start.minute)
            end_clock = (loc_prev_end.hour, loc_prev_end.minute)
        new_start = parse_rental_datetime(
            start_date, tz_name, is_end=False, fallback_clock=start_clock
        )
        new_end = parse_rental_datetime(end_date, tz_name, is_end=True, fallback_clock=end_clock)
        if not new_start or not new_end:
            return self.env._("Provide both pickup and return dates to reschedule your cart.")
        if new_end <= new_start:
            return self.env._("Choose a return date and time strictly after pickup.")
        self.with_context(skip_rental_recompute=True).write(
            {"rental_start_date": new_start, "rental_return_date": new_end}
        )
        warning = self._get_rental_dates_error_message()
        if warning:
            self.with_context(skip_rental_recompute=True).write(
                {"rental_start_date": prev_start, "rental_return_date": prev_end}
            )
            return warning
        self._recompute_rental_prices()
        if "alerts" in self._fields and self.alerts:
            self.alerts = False
        return ""

    def _all_product_available(self):
        if self.is_rental_order:
            scoped = self.with_context(
                start_date=self.rental_start_date, end_date=self.rental_return_date
            )
            return super(SaleOrderWebsiteRenting, scoped)._all_product_available()
        return super()._all_product_available()
