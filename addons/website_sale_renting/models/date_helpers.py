# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from datetime import UTC, date, datetime, time

from odoo.addons.sale_renting.models.periodicity import coerce_datetime, resolve_zone
from odoo.http import request

PAST_PICKUP_GRACE_MINUTES = 15
SHOP_PRICE_PARAM_KEY = "website_sale_renting.shop_compute_rental_price"
TRUTHY_FLAGS = frozenset({"1", "true", "yes", "on"})
FALSY_FLAGS = frozenset({"0", "false", "no", "off"})


def active_request_cart(env):
    """Return the active frontend cart recordset when inside a website HTTP request."""
    if request and getattr(request, "cart", None) is not None:
        return request.cart
    return env["sale.order"]


def is_flag_enabled(value) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in TRUTHY_FLAGS


def shop_rental_pricing_active(env) -> bool:
    raw = env["ir.config_parameter"].sudo().get_str(SHOP_PRICE_PARAM_KEY)
    if not raw:
        return True
    return raw.strip().lower() not in FALSY_FLAGS


def parse_rental_datetime(
    raw_value,
    tz_name: str = "UTC",
    *,
    is_end: bool = False,
    fallback_clock: tuple[int, int] | None = None,
) -> datetime | None:
    """Decode an ISO datetime or YYYY-MM-DD query value into a naive UTC datetime."""
    if not raw_value:
        return None
    if isinstance(raw_value, datetime):
        return coerce_datetime(raw_value)
    text = str(raw_value).strip()
    if not text:
        return None
    if len(text) == 10 and text[4] == "-" and text[7] == "-":
        try:
            day_val = date.fromisoformat(text)
        except ValueError:
            return coerce_datetime(text)
        zone = resolve_zone(tz_name)
        if fallback_clock is not None:
            clock = time(fallback_clock[0], fallback_clock[1], 0)
        else:
            clock = time(23, 59, 59) if is_end else time(0, 0, 0)
        return datetime.combine(day_val, clock, tzinfo=zone).astimezone(UTC).replace(tzinfo=None)
    return coerce_datetime(text)


def localized_clock_float(moment_utc: datetime, tz_name: str) -> float:
    aware = moment_utc.replace(tzinfo=UTC) if moment_utc.tzinfo is None else moment_utc
    local = aware.astimezone(resolve_zone(tz_name))
    return round(local.hour + local.minute / 60.0, 2)


def format_utc_offset_label(tz_name: str) -> str:
    zone = resolve_zone(tz_name)
    offset = datetime.now(zone).utcoffset()
    total_minutes = int(offset.total_seconds() // 60) if offset else 0
    sign = "+" if total_minutes >= 0 else "-"
    hours, minutes = divmod(abs(total_minutes), 60)
    return f"(UTC {sign} {hours:02d}:{minutes:02d})"
