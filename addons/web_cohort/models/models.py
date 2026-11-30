# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date, datetime, timedelta

from dateutil.relativedelta import relativedelta
from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain
from odoo.tools import date_utils, format_date

COHORT_COL_COUNT = 16
COHORT_INTERVALS = ("day", "week", "month", "quarter", "year")


def _bucket_start(val, interval):
    if isinstance(val, datetime):
        d = val.date()
    elif isinstance(val, date):
        d = val
    else:
        d = fields.Date.to_date(str(val)[:10])
    if interval == "day":
        return d
    if interval == "week":
        return date_utils.start_of(d, "week")
    if interval == "month":
        return d.replace(day=1)
    if interval == "quarter":
        return date_utils.start_of(d, "quarter")
    if interval == "year":
        return d.replace(month=1, day=1)
    return d


def _step_bucket(d, interval, offset):
    if interval == "day":
        return d + timedelta(days=offset)
    if interval == "week":
        return d + timedelta(days=7 * offset)
    if interval == "month":
        return d + relativedelta(months=offset)
    if interval == "quarter":
        return d + relativedelta(months=3 * offset)
    if interval == "year":
        return d + relativedelta(years=offset)
    return d


def _format_bucket_label(env, d, interval):
    if interval == "day":
        return format_date(env, d, date_format="dd MMM yyyy")
    if interval == "week":
        iso = d.isocalendar()
        return f"W{iso.week} {iso.year}"
    if interval == "month":
        return format_date(env, d, date_format="MMMM yyyy")
    if interval == "quarter":
        q = ((d.month - 1) // 3) + 1
        return f"Q{q} {d.year}"
    if interval == "year":
        return str(d.year)
    return d.isoformat()


def _format_period_tooltip(env, d, interval):
    if interval == "day":
        return format_date(env, d, date_format="dd MMM yyyy")
    if interval == "week":
        end_d = d + timedelta(days=6)
        left = format_date(env, d, date_format="dd MMM")
        right = format_date(env, end_d, date_format="dd MMM")
        return f"{left} - {right}"
    if interval == "month":
        return format_date(env, d, date_format="MMMM yyyy")
    if interval == "quarter":
        q = ((d.month - 1) // 3) + 1
        return f"Q{q} {d.year}"
    if interval == "year":
        return str(d.year)
    return d.isoformat()


def _resolve_field_meta(model, field_path):
    parts = field_path.split(".")
    cur_model = model
    fobj = None
    for idx, part in enumerate(parts):
        fobj = cur_model._fields.get(part)
        if not fobj:
            return None
        if idx < len(parts) - 1:
            if not getattr(fobj, "comodel_name", None):
                return None
            cur_model = cur_model.env[fobj.comodel_name]
    return fobj


def _as_bound_value(d, is_datetime):
    if is_datetime:
        return datetime(d.year, d.month, d.day, 0, 0, 0)
    return d


def _as_domain_str(d, is_datetime):
    if is_datetime:
        return f"{d.isoformat()} 00:00:00"
    return d.isoformat()


class Base(models.AbstractModel):
    _inherit = "base"

    @api.model
    @api.readonly
    def get_cohort_data(
        self,
        date_start,
        date_stop,
        measure,
        interval,
        domain,
        mode,
        timeline,
    ):
        """Compute 16-period cohort retention or churn table and weighted averages."""
        if interval not in COHORT_INTERVALS:
            raise UserError(self.env._("Unsupported cohort interval: %s", interval))
        if mode not in ("retention", "churn"):
            raise UserError(self.env._("Unsupported cohort mode: %s", mode))
        if timeline not in ("forward", "backward"):
            raise UserError(self.env._("Unsupported cohort timeline: %s", timeline))

        start_field = _resolve_field_meta(self, date_start)
        stop_field = _resolve_field_meta(self, date_stop)
        if not start_field or not stop_field:
            raise UserError(
                self.env._(
                    "Cohort date fields '%s' and '%s' must exist on model '%s'.",
                    date_start,
                    date_stop,
                    self._name,
                )
            )

        start_is_dt = start_field.type == "datetime"
        stop_is_dt = stop_field.type == "datetime"
        use_count = not measure or measure == "__count"

        measure_field = None if use_count else self._fields.get(measure)
        if not use_count and not measure_field:
            raise UserError(self.env._("Unknown cohort measure '%s'.", measure))

        if use_count:
            agg_spec = "__count"
        elif measure_field.type == "many2one":
            agg_spec = f"{measure}:count_distinct"
        else:
            agg_spec = f"{measure}:sum"

        base_clauses = [(date_start, "!=", False)]
        if not use_count:
            base_clauses.append((measure, "!=", False))
        full_domain = Domain.AND([Domain(domain or []), Domain(base_clauses)])

        row_groups = self._read_group(
            full_domain,
            groupby=[f"{date_start}:{interval}"],
            aggregates=[agg_spec],
        )

        # Normalize and sort cohorts chronologically
        cohorts = []
        for grp_date, raw_val in row_groups:
            if not grp_date:
                continue
            b_start = _bucket_start(grp_date, interval)
            total_val = float(raw_val or 0.0)
            cohorts.append((b_start, total_val))
        cohorts.sort(key=lambda item: item[0])

        today_date = fields.Date.context_today(self)
        now_dt = fields.Datetime.now()
        is_churn = mode == "churn"

        rows_out = []
        col_weighted_num = [0.0] * COHORT_COL_COUNT
        col_weighted_den = [0.0] * COHORT_COL_COUNT
        col_counts = [0] * COHORT_COL_COUNT
        total_row_values = 0.0

        for cohort_start, sum_value in cohorts:
            cohort_next = _step_bucket(cohort_start, interval, 1)
            row_domain = [
                (date_start, ">=", _as_domain_str(cohort_start, start_is_dt)),
                (date_start, "<", _as_domain_str(cohort_next, start_is_dt)),
            ]
            row_full_domain = Domain.AND([full_domain, Domain(row_domain)])

            # Group stops within this cohort by date_stop:interval
            stop_groups = self._read_group(
                row_full_domain,
                groupby=[f"{date_stop}:{interval}"],
                aggregates=[agg_spec],
            )
            stop_map = {}
            for raw_stop, raw_sval in stop_groups:
                if not raw_stop:
                    continue
                sb = _bucket_start(raw_stop, interval)
                stop_map[sb] = stop_map.get(sb, 0.0) + float(raw_sval or 0.0)

            offsets = (
                list(range(COHORT_COL_COUNT))
                if timeline == "forward"
                else list(range(-(COHORT_COL_COUNT - 1), 1))
            )

            first_col_start = _step_bucket(cohort_start, interval, offsets[0])
            # Records stopping before first column reduce starting retained pool (R2)
            pre_stopped = sum(v for sb, v in stop_map.items() if sb < first_col_start)
            initial_value = sum_value - pre_stopped
            initial_churn = pre_stopped

            remaining = initial_value
            churn_acc = initial_churn
            cols_out = []

            for col_idx, offset in enumerate(offsets):
                col_start = _step_bucket(cohort_start, interval, offset)
                col_next = _step_bucket(col_start, interval, 1)

                is_future = (
                    _as_bound_value(col_start, stop_is_dt) > now_dt
                    if stop_is_dt
                    else col_start > today_date
                )

                if is_future:
                    cols_out.append(
                        {
                            "value": "-",
                            "churn_value": "-",
                            "percentage": "",
                        }
                    )
                    continue

                stopped_here = stop_map.get(col_start, 0.0)
                remaining = remaining - stopped_here
                churn_acc = churn_acc + stopped_here

                if sum_value:
                    ret_frac = remaining / sum_value
                    churn_frac = 1.0 - ret_frac
                else:
                    ret_frac = 0.0
                    churn_frac = 0.0

                active_frac = churn_frac if is_churn else ret_frac
                pct = round(100.0 * active_frac, 1)

                col_weighted_num[col_idx] += 100.0 * active_frac * sum_value
                col_weighted_den[col_idx] += sum_value
                col_counts[col_idx] += 1

                cell_domain = row_domain + [
                    (date_stop, ">=", _as_domain_str(col_start, stop_is_dt)),
                    (date_stop, "<", _as_domain_str(col_next, stop_is_dt)),
                ]
                cols_out.append(
                    {
                        "value": int(remaining) if use_count else round(remaining, 4),
                        "churn_value": int(churn_acc) if use_count else round(churn_acc, 4),
                        "percentage": pct,
                        "domain": cell_domain,
                        "period": _format_period_tooltip(self.env, col_start, interval),
                    }
                )

            total_row_values += sum_value
            rows_out.append(
                {
                    "date": _format_bucket_label(self.env, cohort_start, interval),
                    "value": int(sum_value) if use_count else round(sum_value, 4),
                    "domain": row_domain,
                    "columns": cols_out,
                }
            )

        avg_value = (total_row_values / len(rows_out)) if rows_out else 0.0
        columns_avg = {}
        for idx in range(COHORT_COL_COUNT):
            cnt = col_counts[idx]
            den = col_weighted_den[idx]
            avg_pct = round(col_weighted_num[idx] / den, 1) if (cnt and den) else 0.0
            columns_avg[str(idx)] = {
                "percentage": avg_pct,
                "count": cnt,
            }

        return {
            "rows": rows_out,
            "avg": {
                "avg_value": round(avg_value, 2),
                "columns_avg": columns_avg,
            },
        }
