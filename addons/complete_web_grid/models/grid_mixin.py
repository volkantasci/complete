# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import calendar
from datetime import date, datetime, timedelta

from odoo import api, fields, models
from odoo.fields import Domain


def _grid_buckets(span, anchor_date):
    """Build ordered time columns and overall [start, end) boundary for the span."""
    today = date.today()
    if span == "month":
        first = anchor_date.replace(day=1)
        _, last_day = calendar.monthrange(first.year, first.month)
        end = first + timedelta(days=last_day)
        step = "day"
        period_label = first.strftime("%B %Y")
        cols = []
        cursor = first
        while cursor < end:
            nxt = cursor + timedelta(days=1)
            cols.append(
                {
                    "key": cursor.isoformat(),
                    "label": cursor.strftime("%a %d"),
                    "short_label": str(cursor.day),
                    "start": cursor.isoformat(),
                    "end": nxt.isoformat(),
                    "is_today": cursor == today,
                    "is_weekend": cursor.weekday() >= 5,
                }
            )
            cursor = nxt
        return first, end, step, period_label, cols

    if span == "year":
        first = date(anchor_date.year, 1, 1)
        end = date(anchor_date.year + 1, 1, 1)
        step = "month"
        period_label = str(anchor_date.year)
        cols = []
        for month in range(1, 13):
            m_start = date(anchor_date.year, month, 1)
            m_end = (
                date(anchor_date.year + 1, 1, 1)
                if month == 12
                else date(anchor_date.year, month + 1, 1)
            )
            cols.append(
                {
                    "key": m_start.strftime("%Y-%m"),
                    "label": m_start.strftime("%b %Y"),
                    "short_label": m_start.strftime("%b"),
                    "start": m_start.isoformat(),
                    "end": m_end.isoformat(),
                    "is_today": today.year == anchor_date.year and today.month == month,
                    "is_weekend": False,
                }
            )
        return first, end, step, period_label, cols

    # Default: ISO week (Monday .. Sunday)
    first = anchor_date - timedelta(days=anchor_date.weekday())
    end = first + timedelta(days=7)
    step = "day"
    iso_year, iso_week, _ = first.isocalendar()
    last_day = (end - timedelta(days=1)).strftime("%d %b")
    period_label = f"W{iso_week:02d} {iso_year} ({first.strftime('%d %b')} – {last_day})"
    cols = []
    for offset in range(7):
        cur = first + timedelta(days=offset)
        nxt = cur + timedelta(days=1)
        cols.append(
            {
                "key": cur.isoformat(),
                "label": cur.strftime("%a %d %b"),
                "short_label": cur.strftime("%a %d"),
                "start": cur.isoformat(),
                "end": nxt.isoformat(),
                "is_today": cur == today,
                "is_weekend": cur.weekday() >= 5,
            }
        )
    return first, end, step, period_label, cols


def _normalize_group_value(raw_value):
    """Convert an Odoo 20 _read_group bucket key into (key_token, label, domain_val)."""
    if raw_value is False or raw_value is None:
        return ("__empty__", "Undefined", False)
    if isinstance(raw_value, models.BaseModel):
        if not raw_value:
            return ("__empty__", "Undefined", False)
        return (str(raw_value.id), raw_value.display_name or str(raw_value.id), raw_value.id)
    return (str(raw_value), str(raw_value), raw_value)


def _bucket_key(raw_dt, step):
    if not raw_dt:
        return None
    if isinstance(raw_dt, datetime):
        d = raw_dt.date()
    elif isinstance(raw_dt, date):
        d = raw_dt
    else:
        d = fields.Date.to_date(str(raw_dt)[:10])
    if step == "month":
        return d.strftime("%Y-%m")
    return d.isoformat()


class Base(models.AbstractModel):
    _inherit = "base"

    @api.model
    def complete_grid_read(
        self,
        domain,
        row_fields,
        col_field,
        measure_field,
        span="week",
        anchor=None,
    ):
        """Aggregate records into a time-bucketed row x column matrix."""
        self.check_access("read")
        anchor_date = fields.Date.to_date(anchor) if anchor else fields.Date.context_today(self)
        range_start, range_end, step, period_label, columns = _grid_buckets(span, anchor_date)
        col_index = {c["key"]: idx for idx, c in enumerate(columns)}

        col_meta = self._fields.get(col_field)
        if col_meta and col_meta.type == "datetime":
            start_bound = datetime.combine(range_start, datetime.min.time())
            end_bound = datetime.combine(range_end, datetime.min.time())
        else:
            start_bound = range_start
            end_bound = range_end

        full_domain = Domain.AND(
            [
                Domain(domain or []),
                Domain(col_field, ">=", start_bound),
                Domain(col_field, "<", end_bound),
            ]
        )

        valid_row_fields = [f for f in (row_fields or []) if f in self._fields]
        groupby = [*valid_row_fields, f"{col_field}:{step}"]
        aggregates = [f"{measure_field}:sum", "__count"]
        grouped = self._read_group(full_domain, groupby=groupby, aggregates=aggregates)

        row_map = {}
        col_totals = [0.0] * len(columns)
        grand_total = 0.0

        for entry in grouped:
            row_vals = entry[: len(valid_row_fields)]
            col_raw = entry[len(valid_row_fields)]
            amount = float(entry[len(valid_row_fields) + 1] or 0.0)
            count = int(entry[len(valid_row_fields) + 2] or 0)

            bkey = _bucket_key(col_raw, step)
            if bkey not in col_index:
                continue
            c_idx = col_index[bkey]

            key_parts = []
            labels = []
            row_domain = []
            for fname, raw_v in zip(valid_row_fields, row_vals, strict=True):
                fobj = self._fields[fname]
                token, label, dom_val = _normalize_group_value(raw_v)
                if fobj.type == "selection" and raw_v:
                    sel = dict(fobj._description_selection(self.env))
                    label = sel.get(raw_v, label)
                key_parts.append(f"{fname}:{token}")
                labels.append(label)
                row_domain.append([fname, "=", dom_val])

            rkey = "|".join(key_parts) or "__all__"
            if rkey not in row_map:
                row_map[rkey] = {
                    "key": rkey,
                    "labels": labels or [self._description or self._name],
                    "label": " / ".join(labels) if labels else (self._description or self._name),
                    "domain": row_domain,
                    "values": [0.0] * len(columns),
                    "counts": [0] * len(columns),
                    "total": 0.0,
                }
            row_entry = row_map[rkey]
            row_entry["values"][c_idx] = round(row_entry["values"][c_idx] + amount, 4)
            row_entry["counts"][c_idx] += count
            row_entry["total"] = round(row_entry["total"] + amount, 4)
            col_totals[c_idx] = round(col_totals[c_idx] + amount, 4)
            grand_total = round(grand_total + amount, 4)

        rows = sorted(row_map.values(), key=lambda r: r["label"].lower())
        measure_meta = self._fields.get(measure_field)
        return {
            "anchor": anchor_date.isoformat(),
            "span": span,
            "step": step,
            "range_start": range_start.isoformat(),
            "range_end": range_end.isoformat(),
            "period_label": period_label,
            "columns": columns,
            "rows": rows,
            "col_totals": col_totals,
            "grand_total": grand_total,
            "measure_label": measure_meta.string if measure_meta else measure_field,
        }

    @api.model
    def complete_grid_adjust(
        self,
        domain,
        row_domain,
        col_field,
        col_start,
        col_end,
        measure_field,
        new_value,
        old_value,
    ):
        """Apply an inline numeric cell edit by adjusting or creating a backing record."""
        delta = round(float(new_value) - float(old_value), 4)
        if delta == 0.0:
            return {"delta": 0.0, "record_id": False}

        col_meta = self._fields.get(col_field)
        start_d = fields.Date.to_date(col_start)
        end_d = fields.Date.to_date(col_end)
        if col_meta and col_meta.type == "datetime":
            start_bound = datetime.combine(start_d, datetime.min.time())
            end_bound = datetime.combine(end_d, datetime.min.time())
        else:
            start_bound = start_d
            end_bound = end_d

        cell_domain = Domain.AND(
            [
                Domain(domain or []),
                Domain(row_domain or []),
                Domain(col_field, ">=", start_bound),
                Domain(col_field, "<", end_bound),
            ]
        )
        existing = self.search(cell_domain, limit=1, order="id desc")
        if existing:
            self.check_access("write")
            updated = round(float(existing[measure_field] or 0.0) + delta, 4)
            existing.write({measure_field: updated})
            return {"delta": delta, "record_id": existing.id, "value": updated}

        self.check_access("create")
        create_vals = {
            col_field: start_bound,
            measure_field: delta,
        }
        for clause in row_domain or []:
            if (
                isinstance(clause, list | tuple)
                and len(clause) == 3
                and clause[1] == "="
                and clause[0] in self._fields
                and clause[2] is not False
            ):
                create_vals[clause[0]] = clause[2]
        if "name" in self._fields and "name" not in create_vals and self._fields["name"].required:
            create_vals["name"] = "/"
        record = self.create(create_vals)
        return {"delta": delta, "record_id": record.id, "value": delta}
