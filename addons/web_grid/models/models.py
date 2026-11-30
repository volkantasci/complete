# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date, datetime

from odoo import api, fields, models
from odoo.fields import Domain


def _serialize_group_val(raw_val, field_obj, env):
    if raw_val is False or raw_val is None:
        return ("__none__", False, "", None)
    if isinstance(raw_val, models.BaseModel):
        if not raw_val:
            return ("__none__", False, "", None)
        return (str(raw_val.id), raw_val.id, raw_val.display_name or str(raw_val.id), raw_val.id)
    if field_obj and field_obj.type == "selection":
        sel = dict(field_obj._description_selection(env))
        return (str(raw_val), raw_val, sel.get(raw_val, str(raw_val)), None)
    return (str(raw_val), raw_val, str(raw_val), None)


def _col_bucket_key(raw_col, step):
    if not raw_col:
        return None
    if isinstance(raw_col, datetime):
        d = raw_col.date()
    elif isinstance(raw_col, date):
        d = raw_col
    else:
        d = fields.Date.to_date(str(raw_col)[:10])
    if step == "month":
        return d.strftime("%Y-%m")
    return d.isoformat()


class Base(models.AbstractModel):
    _inherit = "base"

    @api.model
    def grid_update_cell(self, domain, measure_field_name, value):
        """Model-level hook to apply a delta change to a grid cell."""
        raise NotImplementedError(
            self.env._("Inline grid editing is not implemented on model '%s'.", self._name)
        )

    @api.model
    def grid_unavailability(self, start_date, end_date, groupby="", res_ids=()):
        """Model-level hook returning unavailable ISO dates keyed by group ID or False."""
        return {}

    @api.model
    def web_grid_read_matrix(
        self,
        domain,
        row_fields,
        section_field,
        col_field,
        measure_field,
        measure_operator="sum",
        readonly_field=None,
        readonly_operator="bool_and",
        start_date=None,
        end_date=None,
        step="day",
    ):
        """Fetch aggregated 2D grid cells and section groupings in a single server call."""
        self.check_access("read")
        start_d = fields.Date.to_date(start_date) if start_date else fields.Date.context_today(self)
        end_d = fields.Date.to_date(end_date) if end_date else start_d

        col_meta = self._fields.get(col_field)
        if col_meta and col_meta.type == "datetime":
            start_bound = datetime.combine(start_d, datetime.min.time())
            end_bound = datetime.combine(end_d, datetime.max.time())
        else:
            start_bound = start_d
            end_bound = end_d

        full_domain = Domain.AND(
            [
                Domain(domain or []),
                Domain(col_field, ">=", start_bound),
                Domain(col_field, "<=", end_bound),
            ]
        )

        valid_section = section_field if section_field and section_field in self._fields else None
        valid_rows = [f for f in (row_fields or []) if f in self._fields and f != valid_section]
        group_fields = ([valid_section] if valid_section else []) + valid_rows
        groupby = [*group_fields, f"{col_field}:{step}"]

        if measure_field == "__count":
            aggregates = ["__count"]
        else:
            op = measure_operator or "sum"
            aggregates = [f"{measure_field}:{op}", "__count"]
        has_ro = bool(readonly_field and readonly_field in self._fields)
        if has_ro:
            ro_op = readonly_operator or "bool_and"
            aggregates.append(f"{readonly_field}:{ro_op}")

        grouped = self._read_group(full_domain, groupby=groupby, aggregates=aggregates)

        entries = []
        section_ids = set()
        row_res_ids = {f: set() for f in valid_rows}
        n_grp = len(group_fields)
        for item in grouped:
            grp_vals = item[:n_grp]
            col_raw = item[n_grp]
            if measure_field == "__count":
                val = float(item[n_grp + 1] or 0.0)
                cnt = int(item[n_grp + 1] or 0)
                ro_idx = n_grp + 2
            else:
                val = float(item[n_grp + 1] or 0.0)
                cnt = int(item[n_grp + 2] or 0)
                ro_idx = n_grp + 3
            is_ro = bool(item[ro_idx]) if has_ro else False

            bkey = _col_bucket_key(col_raw, step)
            if not bkey:
                continue

            sec_info = None
            row_parts = []
            offset = 0
            if valid_section:
                tok, dom_v, label, res_id = _serialize_group_val(
                    grp_vals[0], self._fields.get(valid_section), self.env
                )
                sec_info = {
                    "field": valid_section,
                    "token": tok,
                    "value": dom_v,
                    "label": label,
                    "res_id": res_id,
                }
                if res_id:
                    section_ids.add(res_id)
                offset = 1

            for idx, fname in enumerate(valid_rows):
                tok, dom_v, label, res_id = _serialize_group_val(
                    grp_vals[offset + idx], self._fields.get(fname), self.env
                )
                row_parts.append(
                    {
                        "field": fname,
                        "token": tok,
                        "value": dom_v,
                        "label": label,
                        "res_id": res_id,
                    }
                )
                if res_id:
                    row_res_ids[fname].add(res_id)

            entries.append(
                {
                    "section": sec_info,
                    "rows": row_parts,
                    "col_key": bkey,
                    "value": round(val, 4),
                    "count": cnt,
                    "readonly": is_ro,
                }
            )

        return {
            "entries": entries,
            "section_ids": sorted(section_ids),
            "row_res_ids": {k: sorted(v) for k, v in row_res_ids.items()},
        }
