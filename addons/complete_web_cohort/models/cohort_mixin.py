# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date, datetime, timedelta

from dateutil.relativedelta import relativedelta
from odoo import api, fields, models


def _to_date(value):
    if not value:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return fields.Date.to_date(str(value)[:10])


def _period_start(dt_val, interval):
    if interval == "day":
        return dt_val
    if interval == "week":
        return dt_val - timedelta(days=dt_val.weekday())
    if interval == "year":
        return date(dt_val.year, 1, 1)
    return date(dt_val.year, dt_val.month, 1)


def _period_step(base_date, interval, delta):
    if interval == "day":
        return base_date + timedelta(days=delta)
    if interval == "week":
        return base_date + timedelta(days=7 * delta)
    if interval == "year":
        return base_date + relativedelta(years=delta)
    return base_date + relativedelta(months=delta)


def _period_label(dt_val, interval):
    if interval == "day":
        return dt_val.strftime("%d %b %Y")
    if interval == "week":
        iso_year, iso_week, _ = dt_val.isocalendar()
        return f"W{iso_week:02d} {iso_year}"
    if interval == "year":
        return str(dt_val.year)
    return dt_val.strftime("%B %Y")


def _period_diff(start_bucket, stop_date, interval):
    stop_bucket = _period_start(stop_date, interval)
    if interval == "day":
        return (stop_bucket - start_bucket).days
    if interval == "week":
        return (stop_bucket - start_bucket).days // 7
    if interval == "year":
        return stop_bucket.year - start_bucket.year
    return (stop_bucket.year - start_bucket.year) * 12 + (stop_bucket.month - start_bucket.month)


class Base(models.AbstractModel):
    _inherit = "base"

    @api.model
    def complete_cohort_read(
        self,
        domain,
        date_start,
        date_stop,
        measure="__count",
        interval="month",
        mode="retention",
        timeline="forward",
        periods=16,
    ):
        """Compute cohort retention/churn matrix over start and stop date fields."""
        self.check_access("read")
        periods = max(1, min(int(periods or 16), 24))
        today = fields.Date.context_today(self)
        offsets = list(range(periods)) if timeline == "forward" else list(range(-(periods - 1), 1))

        fields_to_read = [date_start, date_stop]
        use_custom_measure = measure and measure != "__count" and measure in self._fields
        if use_custom_measure and measure not in fields_to_read:
            fields_to_read.append(measure)

        records = self.search_read(domain or [], fields=fields_to_read)
        buckets = {}

        for rec in records:
            d_start = _to_date(rec.get(date_start))
            if not d_start:
                continue
            d_stop = _to_date(rec.get(date_stop))
            weight = float(rec.get(measure) or 0.0) if use_custom_measure else 1.0
            b_start = _period_start(d_start, interval)
            if b_start not in buckets:
                buckets[b_start] = {
                    "bucket": b_start,
                    "label": _period_label(b_start, interval),
                    "total_value": 0.0,
                    "record_ids": [],
                    "items": [],
                }
            buckets[b_start]["total_value"] += weight
            buckets[b_start]["record_ids"].append(rec["id"])
            buckets[b_start]["items"].append((rec["id"], d_stop, weight))

        sorted_keys = sorted(buckets.keys())
        rows = []
        col_weighted_pct = [0.0] * len(offsets)
        col_weight_sum = [0.0] * len(offsets)
        total_baseline = 0.0

        for b_start in sorted_keys:
            entry = buckets[b_start]
            base_val = entry["total_value"]
            total_baseline += base_val
            cells = []

            for idx, off in enumerate(offsets):
                col_date = _period_step(b_start, interval, off)
                if timeline == "forward" and col_date > today:
                    cells.append({
                        "offset": off,
                        "value": None,
                        "percentage": None,
                        "record_ids": [],
                        "future": True,
                    })
                    continue

                retained = 0.0
                retained_ids = []
                for rec_id, d_stop, weight in entry["items"]:
                    if timeline == "forward":
                        is_active = (
                            d_stop is None or _period_diff(b_start, d_stop, interval) >= off
                        )
                    else:
                        is_active = (
                            d_stop is not None and _period_diff(b_start, d_stop, interval) <= off
                        )
                    if is_active:
                        retained += weight
                        retained_ids.append(rec_id)

                if base_val > 0:
                    ret_pct = round((retained / base_val) * 100.0, 1)
                else:
                    ret_pct = 0.0

                if mode == "churn":
                    shown_val = round(base_val - retained, 4)
                    shown_pct = round(100.0 - ret_pct, 1)
                    shown_ids = [rid for rid in entry["record_ids"] if rid not in retained_ids]
                else:
                    shown_val = round(retained, 4)
                    shown_pct = ret_pct
                    shown_ids = retained_ids

                col_weighted_pct[idx] += shown_pct * base_val
                col_weight_sum[idx] += base_val
                cells.append({
                    "offset": off,
                    "value": shown_val,
                    "percentage": shown_pct,
                    "record_ids": shown_ids,
                    "future": False,
                })

            rows.append({
                "key": b_start.isoformat(),
                "label": entry["label"],
                "total_value": round(base_val, 4),
                "record_ids": entry["record_ids"],
                "cells": cells,
            })

        avg_columns = [
            round(col_weighted_pct[i] / col_weight_sum[i], 1) if col_weight_sum[i] > 0 else None
            for i in range(len(offsets))
        ]
        headers = [f"+{o}" if o >= 0 else str(o) for o in offsets]
        measure_label = (
            self._fields[measure].string if use_custom_measure else "Count"
        )
        return {
            "interval": interval,
            "mode": mode,
            "timeline": timeline,
            "measure": measure or "__count",
            "measure_label": measure_label,
            "headers": headers,
            "offsets": offsets,
            "rows": rows,
            "avg_columns": avg_columns,
            "total_baseline": round(total_baseline, 4),
        }
