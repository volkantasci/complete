# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import UTC, date, datetime, time, timedelta

from odoo import fields
from odoo.addons.sale_renting.models.periodicity import resolve_zone
from odoo.addons.website_sale.controllers.main import WebsiteSale
from odoo.http import request, route

from ..models.date_helpers import (
    is_flag_enabled,
    parse_rental_datetime,
    shop_rental_pricing_active,
)

MAX_CONSTRAINT_SPAN_DAYS = 366
DEFAULT_CONSTRAINT_SPAN_DAYS = 62


def _collect_hourly_slots(start_loc: datetime, stop_loc: datetime, floor_loc: datetime | None):
    slots = []
    cursor = start_loc.replace(minute=0, second=0, microsecond=0)
    if cursor < start_loc:
        cursor += timedelta(hours=1)
    while cursor <= stop_loc:
        if floor_loc is None or cursor >= floor_loc:
            slots.append((cursor.hour, cursor.minute))
        cursor += timedelta(hours=1)
    return slots


def _build_working_schedule(calendar, start_day: date, end_day: date, tz_name: str) -> dict:
    zone = resolve_zone(tz_name)
    now_loc = fields.Datetime.now().replace(tzinfo=UTC).astimezone(zone)
    next_hour_loc = now_loc.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    today_loc = now_loc.date()
    per_day: dict[str, set[tuple[int, int]]] = {}
    if calendar:
        win_start = datetime.combine(start_day, time(0, 0, 0), tzinfo=zone).astimezone(UTC)
        win_stop = datetime.combine(
            end_day + timedelta(days=1), time(0, 0, 0), tzinfo=zone
        ).astimezone(UTC)
        intervals = calendar._work_intervals_batch(win_start, win_stop).get(False) or ()
        for iv_start, iv_stop, _meta in intervals:
            loc_a = iv_start.astimezone(zone)
            loc_b = iv_stop.astimezone(zone)
            day_cursor = max(loc_a.date(), start_day)
            day_limit = min(loc_b.date(), end_day)
            while day_cursor <= day_limit:
                seg_a = (
                    loc_a
                    if day_cursor == loc_a.date()
                    else datetime.combine(day_cursor, time(0, 0), tzinfo=zone)
                )
                seg_b = (
                    loc_b
                    if day_cursor == loc_b.date()
                    else datetime.combine(day_cursor, time(23, 0), tzinfo=zone)
                )
                floor = next_hour_loc if day_cursor == today_loc else None
                if day_cursor >= today_loc or floor is None:
                    day_slots = _collect_hourly_slots(seg_a, seg_b, floor)
                    if day_slots:
                        per_day.setdefault(day_cursor.isoformat(), set()).update(day_slots)
                day_cursor += timedelta(days=1)
    else:
        day_cursor = start_day
        while day_cursor <= end_day:
            first_hour = next_hour_loc.hour if day_cursor == today_loc else 0
            if day_cursor == today_loc and next_hour_loc.date() > today_loc:
                first_hour = 24
            slots = {(hr, 0) for hr in range(first_hour, 24)}
            if slots:
                per_day[day_cursor.isoformat()] = slots
            day_cursor += timedelta(days=1)
    return {
        iso_day: [{"hour": h, "minute": m} for h, m in sorted(values)]
        for iso_day, values in sorted(per_day.items())
    }


class WebsiteSaleRentingController(WebsiteSale):
    def _get_search_options(self, **post):
        options = super()._get_search_options(**post)
        tz_name = self.env.website.tz or "UTC"
        from_dt = parse_rental_datetime(post.get("start_date"), tz_name, is_end=False)
        to_dt = parse_rental_datetime(post.get("end_date"), tz_name, is_end=True)
        if from_dt and to_dt and to_dt > from_dt:
            options["from_date"] = from_dt
            options["to_date"] = to_dt
        if is_flag_enabled(post.get("rent_only")):
            options["rent_only"] = True
        return options

    def _shop_get_query_url_kwargs(
        self,
        search,
        min_price,
        max_price,
        *,
        start_date=None,
        end_date=None,
        rent_only=None,
        **kwargs,
    ):
        params = super()._shop_get_query_url_kwargs(search, min_price, max_price, **kwargs)
        if start_date:
            params["start_date"] = start_date
        if end_date:
            params["end_date"] = end_date
        if is_flag_enabled(rent_only):
            params["rent_only"] = "true"
        return params

    @route()
    def shop(self, page=0, category=None, search="", min_price=0.0, max_price=0.0, **post):
        tz_name = self.env.website.tz or "UTC"
        start_dt = parse_rental_datetime(post.get("start_date"), tz_name, is_end=False)
        end_dt = parse_rental_datetime(post.get("end_date"), tz_name, is_end=True)
        valid_span = bool(start_dt and end_dt and end_dt > start_dt)
        if valid_span and shop_rental_pricing_active(self.env):
            request.update_context(start_date=start_dt, end_date=end_dt)
        response = super().shop(
            page=page,
            category=category,
            search=search,
            min_price=min_price,
            max_price=max_price,
            **post,
        )
        if hasattr(response, "qcontext"):
            response.qcontext.update(
                {
                    "start_date": start_dt if valid_span else False,
                    "end_date": end_dt if valid_span else False,
                    "rental_start_param": post.get("start_date") if valid_span else "",
                    "rental_end_param": post.get("end_date") if valid_span else "",
                }
            )
        return response

    @route()
    def product(self, product, pricelist=None, **kwargs):
        tz_name = self.env.website.tz or "UTC"
        start_dt = parse_rental_datetime(kwargs.get("start_date"), tz_name, is_end=False)
        end_dt = parse_rental_datetime(kwargs.get("end_date"), tz_name, is_end=True)
        if start_dt and end_dt and end_dt > start_dt:
            request.update_context(start_date=start_dt, end_date=end_dt)
            product = product.with_context(start_date=start_dt, end_date=end_dt)
        return super().product(product, pricelist=pricelist, **kwargs)

    @route(
        route="/rental/product/constraints",
        type="jsonrpc",
        auth="public",
        methods=["POST"],
        website=True,
        readonly=True,
    )
    def rental_product_constraints(self, min_date=None, max_date=None, **_kwargs):
        website = self.env.website
        tz_name = website.tz or "UTC"
        zone = resolve_zone(tz_name)
        now_day = fields.Datetime.now().replace(tzinfo=UTC).astimezone(zone).date()
        parsed_min = parse_rental_datetime(min_date, tz_name, is_end=False)
        parsed_max = parse_rental_datetime(max_date, tz_name, is_end=True)
        start_day = (
            parsed_min.replace(tzinfo=UTC).astimezone(zone).date() if parsed_min else now_day
        )
        default_end = start_day + timedelta(days=DEFAULT_CONSTRAINT_SPAN_DAYS)
        end_day = (
            parsed_max.replace(tzinfo=UTC).astimezone(zone).date() if parsed_max else default_end
        )
        if end_day < start_day:
            end_day = start_day
        if (end_day - start_day).days > MAX_CONSTRAINT_SPAN_DAYS:
            end_day = start_day + timedelta(days=MAX_CONSTRAINT_SPAN_DAYS)
        calendar = self.env.company.sudo().rental_resource_calendar_id
        payload = {
            "has_rental_calendar": bool(calendar),
            "working_days_and_hours": _build_working_schedule(
                calendar, start_day, end_day, tz_name
            ),
            "website_tz": tz_name,
        }
        cart = request.cart
        if cart and cart.is_rental_order:
            min_duration = cart._get_minimum_rental_duration()
            if isinstance(min_duration, timedelta):
                min_duration = int(min_duration.total_seconds())
            if min_duration and min_duration > 0:
                payload["minimum_rental_duration"] = int(min_duration)
        return payload

    @route(
        route="/rental/product/availabilities",
        type="jsonrpc",
        auth="public",
        methods=["POST"],
        website=True,
        readonly=True,
    )
    def rental_product_availabilities(
        self, _product_id=None, _min_date=None, _max_date=None, **_kw
    ):
        return {}
