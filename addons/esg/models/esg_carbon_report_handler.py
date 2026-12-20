# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models
from odoo.addons.account_reports.models.account_report_engine import encode_line_id

SCOPE_LABELS = {
    "direct": "Scope 1: Direct",
    "indirect": "Scope 2: Indirect",
    "indirect_others": "Scope 3: Others Indirect",
    False: "Uncategorized",
}
SCOPE_ORDER = ["direct", "indirect", "indirect_others"]


class EsgCarbonReportHandler(models.AbstractModel):
    _name = "esg.carbon.report.handler"
    _description = "Carbon Footprint Report Handler"
    _inherit = ["account.report.custom.handler",]

    def _normalize_gas_selection(self, raw, gases):
        if raw is None:
            return ["co2"] if "co2" in gases.mapped("code") else (gases[:1].mapped("code") or [])
        if not isinstance(raw, (list, tuple, set)):
            raw = [raw]
        codes = []
        for item in raw:
            if isinstance(item, dict):
                item = item.get("id") or item.get("code")
            if isinstance(item, bool) or item in (None, False):
                continue
            if isinstance(item, int) or (isinstance(item, str) and item.isdigit()):
                rec = self.env["esg.gas"].browse(int(item)).exists()
                if rec and rec.code:
                    codes.append(rec.code)
            elif isinstance(item, str):
                rec = gases.filtered(lambda g, code=item: g.code == code)[:1]
                if not rec:
                    rec = gases.filtered(lambda g, name=item: g.name == name)[:1]
                if rec:
                    codes.append(rec.code)
        seen = set()
        return [code for code in codes if not (code in seen or seen.add(code))]

    def _custom_options_initializer(self, report, options: dict, previous_options=None) -> None:
        prev = previous_options or {}
        gases = self.env["esg.gas"].search([], order="sequence, id")
        if "carbon_report_selected_gas" in prev:
            selected_codes = self._normalize_gas_selection(
                prev.get("carbon_report_selected_gas"), gases
            )
        else:
            selected_codes = self._normalize_gas_selection(None, gases)
        options["carbon_report_selected_gas"] = selected_codes
        options["carbon_report_selected_gases"] = selected_codes
        options["carbon_report_gases"] = [
            {
                "id": gas.id,
                "code": gas.code,
                "name": gas.name,
                "selected": gas.code in selected_codes,
            }
            for gas in gases
        ]
        selected_gases = gases.filtered(lambda gas: gas.code in selected_codes)
        specs = [{"kind": "gas", "code": gas.code} for gas in selected_gases]
        specs.append({"kind": "total", "code": "co2e"})
        options["carbon_report_column_specs"] = specs
        base_cols = []
        for gas in selected_gases:
            base_cols.append(
                {
                    "name": f"{gas.code.upper()} (t)",
                    "expression_label": f"gas_{gas.code}",
                    "figure_type": "float",
                }
            )
        base_cols.append(
            {
                "name": self.env._("Total (t CO2e)"),
                "expression_label": "co2e",
                "figure_type": "float",
            }
        )
        groups = options.get("column_groups") or []
        columns = []
        headers = []
        if len(groups) > 1:
            headers = [
                [
                    {
                        "name": group.get("date", {}).get("string", ""),
                        "colspan": len(base_cols),
                        "shaded": bool(idx % 2),
                    }
                    for idx, group in enumerate(groups)
                ]
            ]
        for g_idx, group in enumerate(groups):
            for c_idx, base_col in enumerate(base_cols):
                columns.append(
                    {
                        **base_col,
                        "column_group_key": group["key"],
                        "shaded": bool((g_idx + c_idx) % 2 == 0),
                        "is_comparison": False,
                        "sortable": False,
                        "blank_if_zero": False,
                    }
                )
        options["column_headers"] = headers
        options["columns"] = columns
        options["show_currency_symbol"] = False
        options["highlight_negative"] = True

    def _get_custom_groupby_map(self) -> dict:
        return {}

    def _source_scope(self, source):
        if source.scope:
            return source.scope
        parent = source.parent_id
        while parent:
            if parent.scope:
                return parent.scope
            parent = parent.parent_id
        return False

    def _collect_data(self, options):
        self.env.flush_all()
        groups = options.get("column_groups") or []
        company_ids = options.get("company_ids") or [self.env.company.id]
        all_sources = self.env["esg.emission.source"]
        all_factors = self.env["esg.emission.factor"]
        data = {}
        for group in groups:
            d_from = fields.Date.to_date(group["date"]["date_from"])
            d_to = fields.Date.to_date(group["date"]["date_to"])
            rows = self.env["esg.carbon.emission.report"].sudo().search(
                [
                    ("company_id", "in", company_ids),
                    ("date", ">=", d_from),
                    ("date", "<=", d_to),
                    ("esg_emission_factor_id", "!=", False),
                ]
            )
            source_map = {}
            factor_map = {}
            for row in rows:
                factor = row.esg_emission_factor_id
                source = factor.source_id
                total_t = (row.esg_emissions_value or 0.0) / 1000.0
                factor_total = factor.esg_emissions_value or 0.0
                factor_entry = factor_map.setdefault(
                    (source.id, factor.id),
                    {"total": 0.0, "gases": {}, "factor": factor, "source": source},
                )
                factor_entry["total"] += total_t
                for gas_line in factor.gas_line_ids:
                    code = gas_line.gas_id.code
                    gas_t = (
                        total_t * (gas_line.esg_emissions_value / factor_total)
                        if factor_total
                        else 0.0
                    )
                    factor_entry["gases"][code] = factor_entry["gases"].get(code, 0.0) + gas_t
                source_entry = source_map.setdefault(
                    source.id, {"total": 0.0, "gases": {}, "source": source}
                )
                source_entry["total"] += total_t
                for gas_line in factor.gas_line_ids:
                    code = gas_line.gas_id.code
                    gas_t = (
                        total_t * (gas_line.esg_emissions_value / factor_total)
                        if factor_total
                        else 0.0
                    )
                    source_entry["gases"][code] = source_entry["gases"].get(code, 0.0) + gas_t
                all_sources |= source
                all_factors |= factor
            data[group["key"]] = {
                "source": source_map,
                "factor": factor_map,
                "date_from": d_from,
                "date_to": d_to,
            }
        # Include ancestors so the hierarchy stays connected.
        for source in list(all_sources):
            parent = source.parent_id
            while parent:
                all_sources |= parent
                parent = parent.parent_id
        # Propagate direct and descendant values upward.
        sorted_sources = all_sources.sorted(key=lambda s: (s.level, s.id), reverse=True)
        for group in groups:
            group_data = data[group["key"]]
            for source in sorted_sources:
                entry = group_data["source"].get(source.id)
                if not entry:
                    continue
                parent = source.parent_id
                if parent and parent in all_sources:
                    parent_entry = group_data["source"].setdefault(
                        parent.id, {"total": 0.0, "gases": {}, "source": parent}
                    )
                    parent_entry["total"] += entry["total"]
                    for code, value in entry["gases"].items():
                        parent_entry["gases"][code] = parent_entry["gases"].get(code, 0.0) + value
        children = {}
        roots = []
        for source in all_sources:
            if source.parent_id and source.parent_id in all_sources:
                children.setdefault(source.parent_id.id, []).append(source)
            else:
                roots.append(source)
        for source_id, children_list in children.items():
            children[source_id] = sorted(
                children_list, key=lambda s: (s.sequence, s.name or "", s.id)
            )
        factors_by_source = {}
        factor_records = {}
        for factor in all_factors:
            factor_records[factor.id] = factor
        for group in groups:
            for source_id, factor_id in data[group["key"]]["factor"]:
                factors_by_source.setdefault(source_id, set()).add(factor_id)
        factors_by_source = {
            source_id: sorted(
                [factor_records[fid] for fid in fids if fid in factor_records],
                key=lambda f: (f.sequence, f.name or "", f.id),
            )
            for source_id, fids in factors_by_source.items()
        }
        roots_by_scope = {}
        for source in roots:
            roots_by_scope.setdefault(self._source_scope(source), []).append(source)
        for scope, source_list in roots_by_scope.items():
            roots_by_scope[scope] = sorted(
                source_list, key=lambda s: (s.sequence, s.name or "", s.id)
            )
        scope_order = list(SCOPE_ORDER)
        if False in roots_by_scope:
            scope_order.append(False)
        return {
            "groups": groups,
            "data": data,
            "sources": all_sources,
            "children": children,
            "factors_by_source": factors_by_source,
            "roots": roots,
            "roots_by_scope": roots_by_scope,
            "scope_order": scope_order,
        }

    def _values_for_source(self, collected, source_id):
        values = {}
        for group in collected["groups"]:
            entry = collected["data"][group["key"]]["source"].get(
                source_id, {"total": 0.0, "gases": {}}
            )
            values[group["key"]] = entry
        return values

    def _values_for_scope(self, collected, scope):
        values = {}
        roots = collected["roots_by_scope"].get(scope, [])
        for group in collected["groups"]:
            total = 0.0
            gases = {}
            group_data = collected["data"][group["key"]]["source"]
            for source in roots:
                entry = group_data.get(source.id)
                if not entry:
                    continue
                total += entry["total"]
                for code, value in entry["gases"].items():
                    gases[code] = gases.get(code, 0.0) + value
            values[group["key"]] = {"total": total, "gases": gases}
        return values

    def _values_for_factor(self, collected, source_id, factor_id):
        values = {}
        for group in collected["groups"]:
            entry = collected["data"][group["key"]]["factor"].get(
                (source_id, factor_id), {"total": 0.0, "gases": {}}
            )
            values[group["key"]] = entry
        return values

    def _values_for_total(self, collected):
        values = {}
        for group in collected["groups"]:
            total = 0.0
            gases = {}
            group_data = collected["data"][group["key"]]["source"]
            for source in collected["roots"]:
                entry = group_data.get(source.id)
                if not entry:
                    continue
                total += entry["total"]
                for code, value in entry["gases"].items():
                    gases[code] = gases.get(code, 0.0) + value
            values[group["key"]] = {"total": total, "gases": gases}
        return values

    def _make_line_cells(self, report, options, collected, line_name, base_domain, values):
        specs = options.get("carbon_report_column_specs") or []
        columns = options.get("columns") or []
        groups = collected["groups"]
        cells = []
        col_index = 0
        for group in groups:
            group_values = values.get(group["key"], {"total": 0.0, "gases": {}})
            domain = list(base_domain) + [
                ("date", ">=", group["date"]["date_from"]),
                ("date", "<=", group["date"]["date_to"]),
            ]
            for spec in specs:
                column = (
                    columns[col_index]
                    if col_index < len(columns)
                    else {"figure_type": "float"}
                )
                if spec["kind"] == "gas":
                    value = group_values.get("gases", {}).get(spec["code"], 0.0)
                else:
                    value = group_values.get("total", 0.0)
                cells.append(
                    report._make_cell(
                        value,
                        column,
                        options,
                        {
                            "auditable": True,
                            "domain": domain,
                            "name": line_name,
                            "audit_model": "esg.carbon.emission.report",
                        },
                    )
                )
                col_index += 1
        return cells

    def _build_lines(self, report, options, force_expand_id=None):
        collected = self._collect_data(options)
        company_ids = options.get("company_ids") or [self.env.company.id]
        unfolded = set(options.get("unfolded_lines") or [])
        unfold_all = bool(options.get("unfold_all"))
        lines = []

        def source_line(source, scope, depth, parent_id):
            line_id = encode_line_id(
                [
                    (None, "carbon_scope", scope if scope else "none"),
                    (None, "carbon_source", source.id),
                ]
            )
            factor_list = collected["factors_by_source"].get(source.id, [])
            child_list = collected["children"].get(source.id, [])
            unfoldable = bool(child_list or factor_list)
            is_open = unfold_all or line_id in unfolded or force_expand_id == line_id
            base_domain = [
                ("company_id", "in", company_ids),
                ("scope", "=", scope if scope else False),
                ("source_id", "child_of", source.id),
            ]
            line = {
                "id": line_id,
                "name": source.name,
                "level": depth + 1,
                "parent_id": parent_id,
                "unfoldable": unfoldable,
                "unfolded": bool(is_open and unfoldable),
                "expand_function": "_expand_carbon_line",
                "columns": self._make_line_cells(
                    report,
                    options,
                    collected,
                    source.name,
                    base_domain,
                    self._values_for_source(collected, source.id),
                ),
            }
            lines.append(line)
            if is_open and unfoldable:
                for child in child_list:
                    source_line(child, scope, depth + 1, line_id)
                for factor in factor_list:
                    factor_id = encode_line_id(
                        [
                            (None, "carbon_scope", scope if scope else "none"),
                            (None, "carbon_source", source.id),
                            (None, "carbon_factor", factor.id),
                        ]
                    )
                    factor_domain = [
                        ("company_id", "in", company_ids),
                        ("scope", "=", scope if scope else False),
                        ("source_id", "=", source.id),
                        ("esg_emission_factor_id", "=", factor.id),
                    ]
                    lines.append(
                        {
                            "id": factor_id,
                            "name": factor.name,
                            "level": depth + 2,
                            "parent_id": line_id,
                            "unfoldable": False,
                            "unfolded": False,
                            "columns": self._make_line_cells(
                                report,
                                options,
                                collected,
                                factor.name,
                                factor_domain,
                                self._values_for_factor(collected, source.id, factor.id),
                            ),
                        }
                    )

        for scope in collected["scope_order"]:
            roots = collected["roots_by_scope"].get(scope, [])
            scope_id = encode_line_id(
                [(None, "carbon_scope", scope if scope else "none")]
            )
            scope_name = self.env._(SCOPE_LABELS.get(scope, "Uncategorized"))
            is_open = unfold_all or scope_id in unfolded or force_expand_id == scope_id
            base_domain = [
                ("company_id", "in", company_ids),
                ("scope", "=", scope if scope else False),
            ]
            lines.append(
                {
                    "id": scope_id,
                    "name": scope_name,
                    "level": 0,
                    "unfoldable": bool(roots),
                    "unfolded": bool(is_open and roots),
                    "expand_function": "_expand_carbon_line",
                    "columns": self._make_line_cells(
                        report,
                        options,
                        collected,
                        scope_name,
                        base_domain,
                        self._values_for_scope(collected, scope),
                    ),
                }
            )
            if is_open and roots:
                for root in roots:
                    source_line(root, scope, 0, scope_id)

        total_name = self.env._("Total Carbon Footprint")
        total_id = encode_line_id([(None, "carbon_total", "all")])
        lines.append(
            {
                "id": total_id,
                "name": total_name,
                "level": 0,
                "is_total": True,
                "unfoldable": False,
                "unfolded": False,
                "columns": self._make_line_cells(
                    report,
                    options,
                    collected,
                    total_name,
                    [("company_id", "in", company_ids)],
                    self._values_for_total(collected),
                ),
            }
        )
        return lines

    def _dynamic_lines_generator(self, report, options: dict) -> list[dict]:
        return self._build_lines(report, options)

    def _expand_carbon_line(
        self, report, options: dict, line_dict_id: str, progress=None, offset=0
    ):
        lines = self._build_lines(report, options, force_expand_id=line_dict_id)
        return [
            line
            for line in lines
            if line.get("parent_id") == line_dict_id and not line.get("is_load_more")
        ]

    def action_audit_cell(self, report, options, action_param):
        params = action_param or {}
        domain = list(params.get("domain") or [])
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Audit Emissions"),
            "res_model": "esg.carbon." "emission.report",
            "view_mode": "list,pivot,graph,form",
            "views": [(False, "list"), (False, "form")],
            "domain": domain,
        }
