# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from odoo import fields

PERIODICITY_CHOICES = [
    ("hours", "Hours"),
    ("days", "Days"),
    ("nights", "Nights"),
    ("weeks", "Weeks"),
]

PERIOD_SECONDS = {
    "hours": 3600,
    "days": 86400,
    "nights": 86400,
    "weeks": 604800,
}

SEARCH_HORIZON_DAYS = (14, 90, 365, 365 * 3)


def normalize_unit_key(periodicity: str) -> str:
    """Group nightly rates alongside daily rates because both advance in 24-hour blocks."""
    return "days" if periodicity == "nights" else periodicity


def count_billing_periods(periodicity: str, start_dt: datetime, end_dt: datetime) -> int:
    """Return the ceiling count of billing units spanning ``start_dt`` to ``end_dt``."""
    unit_len = PERIOD_SECONDS.get(periodicity)
    if not unit_len or not start_dt or not end_dt:
        return 0
    elapsed = (end_dt - start_dt).total_seconds()
    if elapsed <= 0:
        return 0
    return math.ceil(elapsed / unit_len)


def localized_unit_label(env, periodicity: str, plural: bool) -> str:
    """Return the translated singular or plural label matching a periodicity code."""
    singular = {
        "hours": env._("Hour"),
        "days": env._("Day"),
        "nights": env._("Night"),
        "weeks": env._("Week"),
    }
    multiple = {
        "hours": env._("Hours"),
        "days": env._("Days"),
        "nights": env._("Nights"),
        "weeks": env._("Weeks"),
    }
    lookup = multiple if plural else singular
    return lookup.get(periodicity, "")


def format_period_span(env, periodicity: str, start_dt: datetime, end_dt: datetime) -> str:
    """Format a billed rental count and translated unit (for example, '4 Days')."""
    qty = count_billing_periods(periodicity, start_dt, end_dt)
    label = localized_unit_label(env, periodicity, plural=qty != 1)
    return f"{qty} {label}".strip()


def coerce_datetime(value) -> datetime | None:
    """Convert ISO text or datetime-like input to a naive UTC datetime, or return None."""
    if not value:
        return None
    if isinstance(value, str):
        cleaned = value.replace("Z", "+00:00")
        try:
            parsed = datetime.fromisoformat(cleaned)
        except ValueError:
            return fields.Datetime.to_datetime(value)
        if parsed.tzinfo is not None:
            parsed = parsed.astimezone(UTC).replace(tzinfo=None)
        return parsed
    if isinstance(value, datetime) and value.tzinfo is not None:
        return value.astimezone(UTC).replace(tzinfo=None)
    return fields.Datetime.to_datetime(value)


def resolve_zone(tz_name: str | None) -> ZoneInfo:
    """Safely look up an IANA zone name, defaulting to UTC when invalid or absent."""
    if tz_name:
        try:
            return ZoneInfo(tz_name)
        except ZoneInfoNotFoundError:
            return ZoneInfo("UTC")
    return ZoneInfo("UTC")


def apply_clock_hour(moment: datetime, float_hour: float) -> datetime:
    """Overlay a decimal 24-hour clock value onto a timezone-aware datetime."""
    hours = int(float_hour or 0.0)
    minutes = round(((float_hour or 0.0) - hours) * 60)
    if minutes >= 60:
        hours += 1
        minutes = 0
    hours = max(0, min(hours, 23))
    return moment.replace(hour=hours, minute=minutes, second=0, microsecond=0)


def snap_working_moment(calendar, moment: datetime) -> datetime:
    """Advance ``moment`` to the earliest active slot in ``calendar`` up to three years ahead."""
    if not calendar:
        return moment
    target_tz = moment.tzinfo or UTC
    utc_start = moment.astimezone(UTC)
    for days_ahead in SEARCH_HORIZON_DAYS:
        horizon = utc_start + timedelta(days=days_ahead)
        batch = calendar._work_intervals_batch(utc_start, horizon)
        intervals = batch.get(False)
        if not intervals:
            continue
        for iv_start, iv_stop, _meta in intervals:
            if iv_stop > utc_start:
                chosen = iv_start if iv_start > utc_start else utc_start
                return chosen.astimezone(target_tz)
    return moment
