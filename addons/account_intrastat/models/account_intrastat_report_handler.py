# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64
import io
import json
import re

import xlsxwriter
from odoo import fields, models

DIRECTION_BY_MOVE_TYPE = {
    "out_invoice": "dispatch",
    "in_refund": "dispatch",
    "in_invoice": "arrival",
    "out_refund": "arrival",
}
DIRECTION_CODES = {"arrival": "29", "dispatch": "19"}
DIRECTION_LABELS = {"arrival": "Arrival", "dispatch": "Dispatch"}
UNKNOWN_VAT_PLACEHOLDER = "QV999999999999"


class AccountIntrastatReportHandler(
    models.AbstractModel,
):
    _name = "account.intrastat.report.handler"
    _inherit = [
        "account.report.custom.handler",
    ]
    _description = "Intrastat Report Handler"

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _is_services_report(self, report):
        if not report:
            return False
        services = self.env.ref(
            "account_intrastat.intrastat_report_services", raise_if_not_found=False
        )
        if services and report.id == services.id:
            return True
        return "service" in (getattr(report, "name", "") or "").lower()

    def _get_company_ids(self, options):
        return options.get("company_ids") or self.env.companies.ids or [self.env.company.id]

    def _get_date_range(self, options):
        date_info = options.get("date") or {}
        date_from = date_info.get("date_from")
        date_to = date_info.get("date_to")
        if (not date_from or not date_to) and options.get("column_groups"):
            cg_date = options["column_groups"][0].get("date") or {}
            date_from = date_from or cg_date.get("date_from")
            date_to = date_to or cg_date.get("date_to")
        if (not date_from) or (not date_to):
            today = fields.Date.context_today(self)
            fy = self.env.company.compute_fiscalyear_dates(today)
            date_from = date_from or fy["date_from"]
            date_to = date_to or fy["date_to"]
        return fields.Date.to_date(date_from), fields.Date.to_date(date_to)

    def _get_move_types_for_intrastat(
        self,
        intrastat_type,
    ):
        if intrastat_type == "arrival":
            return ["in_invoice", "out_refund"]
        if intrastat_type == "dispatch":
            return ["out_invoice", "in_refund"]
        return list(DIRECTION_BY_MOVE_TYPE)

    def _show_region_code(self):
        country = self.env.company.account_fiscal_country_id or self.env.company.country_id
        return bool(
            country
            and self.env["account.intrastat.code"]
            .sudo()
            .search_count([("type", "=", "region"), ("country_id", "=", country.id)])
        )

    def _has_vat(self, partner):
        vat = (partner.vat or "").strip() if partner else ""
        return bool(vat and vat.upper() not in ("/", "NA", "N/A"))

    def _display_vat(self, partner):
        """Trim the stored VAT and use the unknown-VAT placeholder when nothing remains."""
        trimmed = (partner.vat or "").strip() if partner else ""
        return trimmed or UNKNOWN_VAT_PLACEHOLDER

    def _has_transport(self, entry):
        return bool(entry["transport"] or entry["company"].intrastat_default_transport_mode_id)

    def _is_goods_entry(self, entry):
        product = entry["product"]
        return bool(product and product.type != "service")

    def _missing_partner_ids(self, entries):
        return sorted(
            {e["partner"].id for e in entries if e["partner"] and e["stored_vat"] is False}
        )

    def _missing_transaction_ids(self, entries):
        return sorted({e["line"].id for e in entries if not e["transaction"]})

    def _missing_origin_ids(self, entries):
        return sorted(
            {
                e["line"].id
                for e in entries
                if self._is_goods_entry(e) and not e["origin_country"]
            }
        )

    def _missing_transport_ids(self, entries):
        return sorted(
            {
                e["move"].id
                for e in entries
                if self._is_goods_entry(e) and not self._has_transport(e)
            }
        )

    def action_missing_partner(self, options, params=None):
        options = options or {}
        params = params or {}
        entries = self._get_intrastat_entries(
            options,
            services=bool(params.get("services", options.get("intrastat_services"))),
        )
        return self._list_action(
            "res.partner", self._missing_partner_ids(entries), self.env._("Partners")
        )

    def action_invalid_transport_mode(self, options, params=None):
        options = options or {}
        params = params or {}
        entries = self._get_intrastat_entries(
            options,
            services=bool(params.get("services", options.get("intrastat_services"))),
        )
        return self._list_action(
            "account.move",
            self._missing_transport_ids(entries),
            self.env._("Moves"),
            view_xmlid="account_intrastat.view_move_intrastat_warning_list",
            context={"intrastat_warning": "transport"},
        )

    def action_missing_origin_country(self, options, params=None):
        options = options or {}
        params = params or {}
        entries = self._get_intrastat_entries(
            options,
            services=bool(params.get("services", options.get("intrastat_services"))),
        )
        return self._list_action(
            "account.move.line",
            self._missing_origin_ids(entries),
            self.env._("Invoice Lines"),
            view="list",
            view_xmlid="account_intrastat.view_move_line_intrastat_warning_list",
            context={"intrastat_warning": "origin"},
        )

    def _weight_in_kg(self, product, quantity, line_uom=None):
        if not product:
            return 0.0
        weight_uom = product.product_tmpl_id._get_weight_uom_id_from_ir_config_parameter()
        kg_uom = self.env.ref("uom.product_uom_kgm", raise_if_not_found=False)
        product_weight = product.weight or 0.0
        if kg_uom and weight_uom and weight_uom != kg_uom:
            product_weight = weight_uom._compute_quantity(product_weight, kg_uom)
        qty = quantity or 0.0
        if product.uom_id and line_uom:
            qty = line_uom._compute_quantity(qty, product.uom_id)
        return product_weight * qty

    def _get_intrastat_entries(self, options, services=False):
        date_from, date_to = self._get_date_range(options)
        company_ids = self._get_company_ids(options)
        group = self.env.ref("account.intrastat", raise_if_not_found=False)
        group_countries = group.country_ids if group else self.env["res.country"]
        domain = [
            ("company_id", "in", company_ids),
            ("move_id.move_type", "in", ["out_invoice", "in_invoice", "out_refund", "in_refund"]),
            ("display_type", "=", "product"),
            ("product_id", "!=", False),
            ("date", ">=", date_from),
            ("date", "<=", date_to),
        ]
        if not options.get("all_entries"):
            domain.append(("parent_state", "=", "posted"))
        lines = self.env["account.move.line"].sudo().search(domain)
        entries = []
        for line in lines:
            move = line.move_id
            company = line.company_id or move.company_id
            fiscal = company.account_fiscal_country_id
            if fiscal and fiscal not in group_countries:
                continue
            partner = move.commercial_partner_id or line.partner_id or move.partner_id
            country = move.intrastat_country_id
            if not country and partner:
                candidate = partner.country_id
                if candidate and candidate in group_countries and candidate != fiscal:
                    country = candidate
            if not country or country not in group_countries or country == fiscal:
                continue
            direction = DIRECTION_BY_MOVE_TYPE.get(move.move_type)
            if not direction:
                continue
            product = line.product_id
            code = product.intrastat_code_id
            transaction = line.intrastat_transaction_id
            if not transaction:
                if move.move_type in ("out_refund", "in_refund"):
                    transaction = company.intrastat_default_refund_transaction_code_id
                else:
                    transaction = company.intrastat_default_invoice_transaction_code_id
            origin = line.intrastat_product_origin_country_id or product.intrastat_origin_country_id
            qty = line.quantity or 0.0
            product_qty = qty
            if product.uom_id and line.product_uom_id:
                product_qty = line.product_uom_id._compute_quantity(qty, product.uom_id)
            weight = self._weight_in_kg(product, qty, line.product_uom_id)
            supplementary = 0.0
            if code and code.supplementary_unit:
                supplementary = product_qty * (
                    product.intrastat_supplementary_unit_amount or 0.0
                )
            if direction == "dispatch":
                value = -(line.balance or 0.0)
                value_currency = -(line.amount_currency or 0.0)
            else:
                value = line.balance or 0.0
                value_currency = line.amount_currency or 0.0
            if not line.currency_id or line.currency_id == company.currency_id:
                value_currency = 0.0
            code_matches = bool(
                code
                and (
                    (services and code.type == "service")
                    or (not services and code.type == "commodity")
                )
            )
            entries.append(
                {
                    "line": line,
                    "move": move,
                    "company": company,
                    "partner": partner,
                    "direction": direction,
                    "country": country,
                    "code": code,
                    "code_matches": code_matches,
                    "product": product,
                    "transaction": transaction,
                    "region": company.intrastat_region_id,
                    "origin_country": origin,
                    "transport": move.intrastat_transport_mode_id,
                    "incoterm": move.invoice_incoterm_id,
                    "partner_vat": (partner.vat or "").strip() if partner else "",
                    "stored_vat": partner.vat if partner else False,
                    "has_vat": self._has_vat(partner),
                    "display_vat": self._display_vat(partner),
                    "weight": weight,
                    "supplementary_units": supplementary,
                    "value": value,
                    "value_currency": value_currency,
                }
            )
        return entries

    def _get_columns(self, services, extended=True):
        if services:
            base = [
                ("system", self.env._("System"), "string", False),
                ("country", self.env._("Country"), "string", True),
                ("region", self.env._("Region"), "string", False),
                ("service", self.env._("Service"), "string", False),
                ("origin_country", self.env._("Origin Country"), "string", True),
                ("partner_vat", self.env._("Partner VAT"), "string", True),
                ("value", self.env._("Value"), "monetary", False),
                ("value_currency", self.env._("In Currency"), "monetary", True),
            ]
            if not extended:
                base = [
                    c
                    for c in base
                    if c[0] in ("system", "country", "service", "value", "value_currency")
                ]
            return base
        base = [
            ("system", self.env._("System"), "string", False),
            ("country", self.env._("Country"), "string", True),
            ("transaction", self.env._("Transaction"), "string", False),
            ("region", self.env._("Region"), "string", False),
            ("commodity", self.env._("Commodity"), "string", False),
            ("origin_country", self.env._("Origin Country"), "string", True),
            ("partner_vat", self.env._("Partner VAT"), "string", True),
            ("transport", self.env._("Transport"), "string", False),
            ("incoterm", self.env._("Incoterm"), "string", False),
            ("weight", self.env._("Weight (kg)"), "float", False),
            ("supplementary_units", self.env._("Supplementary Units"), "float", True),
            ("value", self.env._("Value"), "monetary", False),
            ("value_currency", self.env._("Value Currency"), "monetary", True),
        ]
        if not extended:
            base = [
                c
                for c in base
                if c[0]
                in (
                    "system",
                    "country",
                    "transaction",
                    "commodity",
                    "weight",
                    "supplementary_units",
                    "value",
                    "value_currency",
                )
            ]
        return base

    def _option_columns(self, options):
        columns = []
        for name, label, figure_type, shaded in options.get("column_defs", []):
            columns.append(
                {
                    "name": label,
                    "expression_label": name,
                    "figure_type": figure_type,
                    "shaded": shaded,
                    "blank_if_zero": name in ("value_currency",),
                }
            )
        return columns

    def _custom_options_initializer(
        self,
        report,
        options,
        previous_options=None,
    ):
        prev = previous_options or {}
        selected_types = prev.get("intrastat_type") or ["arrival", "dispatch"]
        if isinstance(selected_types, str):
            selected_types = [selected_types]
        selected_types = [t for t in selected_types if t in ("arrival", "dispatch")]
        if not selected_types:
            selected_types = ["arrival", "dispatch"]
        extended = bool(prev.get("intrastat_extended", True))
        grouped = bool(prev.get("intrastat_grouped", True))
        with_vat = bool(prev.get("intrastat_with_vat", False))
        services = self._is_services_report(report)
        column_defs = self._get_columns(services, extended)
        options["intrastat_type"] = selected_types
        options["intrastat_extended"] = extended
        options["intrastat_grouped"] = grouped
        options["intrastat_with_vat"] = with_vat
        options["intrastat_services"] = services
        options["intrastat_included_options"] = [
            {
                "key": "arrival",
                "name": self.env._("Arrivals"),
                "selected": "arrival" in selected_types,
            },
            {
                "key": "dispatch",
                "name": self.env._("Dispatches"),
                "selected": "dispatch" in selected_types,
            },
            {"key": "extended", "name": self.env._("Extended mode"), "selected": extended},
            {
                "key": "with_vat",
                "name": self.env._("Partners with VAT numbers"),
                "selected": with_vat,
            },
        ]
        options["intrastat_direction_options"] = [
            {
                "key": "arrival",
                "name": self.env._("Arrivals"),
                "selected": "arrival" in selected_types,
            },
            {
                "key": "dispatch",
                "name": self.env._("Dispatches"),
                "selected": "dispatch" in selected_types,
            },
        ]
        options["show_currency_symbol"] = True
        options["highlight_negative"] = False
        options["search_bar"] = False
        options["column_headers"] = []
        options["column_defs"] = column_defs
        options["columns"] = self._option_columns(options)
        options["report_name"] = self.env._("Intrastat")
        return options

    def _customize_warnings(self, report, options, warnings):
        services = self._is_services_report(report)
        entries = self._get_intrastat_entries(options, services=services)
        missing_transaction = self._missing_transaction_ids(entries)
        missing_vat = self._missing_partner_ids(entries)
        missing_origin = self._missing_origin_ids(entries)
        missing_transport = self._missing_transport_ids(entries)
        missing_weight = sorted(
            {
                e["product"].product_tmpl_id.id
                for e in entries
                if not services and e["product"] and e["weight"] <= 0
            }
        )
        missing_code = sorted(
            {
                e["product"].product_tmpl_id.id
                for e in entries
                if e["product"] and not e["code_matches"]
            }
        )
        if missing_transaction:
            warnings.append(
                {
                    "id": "intrastat_missing_transaction",
                    "level": "warning",
                    "message": self.env._(
                        "Some lines on this report have no transaction code."
                    ),
                }
            )
        if missing_origin:
            warnings.append(
                {
                    "id": "intrastat_missing_origin",
                    "level": "warning",
                    "message": self.env._("Some goods lines have no country of origin."),
                    "action_text": self.env._("Open invoice lines"),
                    "action": self.action_missing_origin_country(options, {"services": services}),
                }
            )
        if missing_transport:
            warnings.append(
                {
                    "id": "intrastat_missing_transport",
                    "level": "warning",
                    "message": self.env._("Some goods moves have no transport mode."),
                    "action_text": self.env._("Open moves"),
                    "action": self.action_invalid_transport_mode(
                        options, {"services": services}
                    ),
                }
            )
        if missing_vat:
            warnings.append(
                {
                    "id": "intrastat_partners_without_vat",
                    "level": "warning",
                    "message": self.env._("Some partners have no VAT number recorded."),
                    "action_text": self.env._("Open partners"),
                    "action": self.action_missing_partner(options, {"services": services}),
                }
            )
        if missing_weight:
            warnings.append(
                {
                    "id": "intrastat_missing_weight",
                    "level": "warning",
                    "message": self.env._(
                        "Some goods products on this report have no weight configured."
                    ),
                    "action_text": self.env._("Review products"),
                    "action": self._list_action(
                        "product.template", missing_weight, self.env._("Products")
                    ),
                }
            )
        if missing_code:
            warnings.append(
                {
                    "id": "intrastat_missing_service"
                    if services
                    else "intrastat_missing_commodity",
                    "level": "warning",
                    "message": self.env._(
                        "Some products on this report have no matching Intrastat code."
                    ),
                    "action_text": self.env._("Review products"),
                    "action": self._list_action(
                        "product.template", missing_code, self.env._("Products")
                    ),
                }
            )
        # Keep the baseline unposted-entries strip below the Intrastat warnings.
        info_warnings = [w for w in warnings if w.get("id") == "unposted_entries"]
        if info_warnings and warnings[-1] is not info_warnings[-1]:
            warnings[:] = [w for w in warnings if w.get("id") != "unposted_entries"]
            warnings.extend(info_warnings)
        return warnings

    def _list_action(self, model, ids, name, view=None, view_xmlid=None, context=None):
        action = {
            "type": "ir.actions.act_window",
            "name": name,
            "res_model": model,
            "view_mode": "list,form",
            "views": [(False, "list"), (False, "form")],
            "domain": [("id", "in", ids)],
        }
        if view:
            action["view_mode"] = view
            action["views"] = [(False, view)]
        if view_xmlid:
            view_record = self.env.ref(view_xmlid, raise_if_not_found=False)
            if view_record:
                action["views"] = [(view_record.id, "list"), (False, "form")]
                action["view_mode"] = "list,form"
        if context:
            action["context"] = context
        return action

    def _blank_cells(self, report, options, columns):
        return [report._make_cell(None, col, options) for col in columns]

    def _group_key(self, entry, options):
        key = [entry["direction"], entry["country"].id, entry["code"].id]
        if options.get("intrastat_extended", True):
            key.extend(
                [
                    entry["transaction"].id if entry["transaction"] else 0,
                    entry["region"].id if entry["region"] else 0,
                    entry["origin_country"].id if entry["origin_country"] else 0,
                    entry["partner_vat"] or "",
                    entry["transport"].id if entry["transport"] else 0,
                    entry["incoterm"].id if entry["incoterm"] else 0,
                ]
            )
        elif options.get("intrastat_grouped", True):
            key.extend(
                [entry["transaction"].id if entry["transaction"] else 0, entry["partner_vat"] or ""]
            )
        return tuple(key)

    def _group_values(self, groups, entry):
        return {
            "system": (
                f"{DIRECTION_CODES[entry['direction']]} ({DIRECTION_LABELS[entry['direction']]})"
            ),
            "country": entry["country"].name or "",
            "transaction": entry["transaction"].code if entry["transaction"] else "",
            "region": entry["region"].code if entry["region"] else "",
            "commodity": entry["code"].code or "",
            "service": entry["code"].code or "",
            "origin_country": entry["origin_country"].code if entry["origin_country"] else "",
            "partner_vat": entry["display_vat"] or "",
            "transport": entry["transport"].code if entry["transport"] else "",
            "incoterm": entry["incoterm"].code if entry["incoterm"] else "",
            "weight": groups["weight"],
            "supplementary_units": groups["supplementary_units"],
            "value": groups["value"],
            "value_currency": groups["value_currency"],
        }

    def _build_row_cells(self, report, options, columns, values):
        cells = []
        for col in columns:
            label = col.get("expression_label")
            raw = values.get(label)
            if label in ("weight", "supplementary_units"):
                raw = raw if raw else 0.0
                cell = report._make_cell(raw, col, options)
                cell["name"] = f"{raw:.1f}" if raw else ""
            elif label in ("value_currency",):
                cell = report._make_cell(raw or None, col, options)
            elif label == "value":
                cell = report._make_cell(raw or 0.0, col, options)
            else:
                cell = report._make_cell(raw or "", col, options)
            cells.append(cell)
        return cells

    def _dynamic_lines_generator(self, report, options):
        services = self._is_services_report(report)
        columns = options.get("columns") or self._option_columns(options)
        entries = self._get_intrastat_entries(options, services=services)
        selected = options.get("intrastat_type") or ["arrival", "dispatch"]
        with_vat = bool(options.get("intrastat_with_vat"))
        usable = []
        for entry in entries:
            if not entry["code_matches"]:
                continue
            if entry["direction"] not in selected:
                continue
            if with_vat and not self._has_vat(entry["partner"]):
                continue
            usable.append(entry)
        groups = {}
        for entry in usable:
            key = self._group_key(entry, options)
            slot = groups.setdefault(
                key,
                {
                    "entry": entry,
                    "weight": 0.0,
                    "supplementary_units": 0.0,
                    "value": 0.0,
                    "value_currency": 0.0,
                    "entries": [],
                },
            )
            slot["weight"] += entry["weight"]
            slot["supplementary_units"] += entry["supplementary_units"]
            slot["value"] += entry["value"]
            slot["value_currency"] += entry["value_currency"]
            slot["entries"].append(entry)
        for slot in groups.values():
            slot["supplementary_units"] = round(slot["supplementary_units"], 2)
        lines = []
        lines.append(
            {
                "id": "intrastat_header",
                "name": self.env._("Intrastat"),
                "level": 0,
                "is_section_bar": True,
                "columns": self._blank_cells(report, options, columns),
            }
        )
        unfolded = set(options.get("unfolded_lines") or [])
        total = 0.0

        def sort_key(item):
            key, slot = item
            entry = slot["entry"]
            direction_order = 0 if entry["direction"] == "arrival" else 1
            return (
                direction_order,
                entry["country"].code or "",
                entry["code"].code or "",
                entry["partner_vat"] or "",
                key,
            )

        for key, slot in sorted(groups.items(), key=sort_key):
            entry = slot["entry"]
            total += slot["value"]
            label_parts = [DIRECTION_LABELS[entry["direction"]]]
            if entry["partner_vat"]:
                label_parts.append(entry["partner_vat"])
            label_parts.append(entry["code"].code or "")
            label_parts.append(entry["country"].code or "")
            line_id = "intrastat_group_" + base64.urlsafe_b64encode(
                json.dumps(list(key)).encode("utf-8")
            ).decode("ascii")
            values = self._group_values(slot, entry)
            lines.append(
                {
                    "id": line_id,
                    "name": " - ".join(p for p in label_parts if p),
                    "level": 1,
                    "unfoldable": True,
                    "unfolded": line_id in unfolded,
                    "expand_function": "_expand_intrastat_line",
                    "model": "account.move.line",
                    "res_id": entry["line"].id,
                    "columns": self._build_row_cells(report, options, columns, values),
                }
            )
        if groups:
            total_values = {"value": total}
            lines.append(
                {
                    "id": "intrastat_total",
                    "name": self.env._("Total Intrastat"),
                    "level": 0,
                    "is_total": True,
                    "columns": [
                        report._make_cell(
                            total_values.get(col.get("expression_label"))
                            if col.get("expression_label") == "value"
                            else None,
                            col,
                            options,
                        )
                        for col in columns
                    ],
                }
            )
        return lines

    def _expand_intrastat_line(self, report, options, line_dict_id, progress=None, offset=0):
        prefix = "intrastat_group_"
        if not line_dict_id or not line_dict_id.startswith(prefix):
            return []
        try:
            key = tuple(
                json.loads(
                    base64.urlsafe_b64decode(line_dict_id[len(prefix) :].encode("ascii")).decode(
                        "utf-8"
                    )
                )
            )
        except Exception:
            return []
        services = self._is_services_report(report)
        columns = options.get("columns") or self._option_columns(options)
        entries = self._get_intrastat_entries(options, services=services)
        with_vat = bool(options.get("intrastat_with_vat"))
        rows = []
        for entry in entries:
            if (
                not entry["code_matches"]
                or (with_vat and not self._has_vat(entry["partner"]))
                or self._group_key(entry, options) != key
            ):
                continue
            if offset and len(rows) < offset:
                rows.append(None)
                continue
            values = self._group_values(
                {
                    "weight": entry["weight"],
                    "supplementary_units": entry["supplementary_units"],
                    "value": entry["value"],
                    "value_currency": entry["value_currency"],
                },
                entry,
            )
            line = entry["line"]
            move = entry["move"]
            rows.append(
                {
                    "id": f"{line_dict_id}_{line.id}",
                    "name": f"{move.name} - {line.name or entry['product'].display_name}",
                    "level": 2,
                    "parent_id": line_dict_id,
                    "model": "account.move",
                    "res_id": move.id,
                    "columns": self._build_row_cells(report, options, columns, values),
                }
            )
        return [row for row in rows if row]

    def export_to_xlsx(self, options, response=None, report=None):
        report = report or self.env["account.report"].browse(int(options.get("report_id") or 0))
        if not report:
            report = self.env.ref("account_intrastat.intrastat_report")
        resolved = report.get_options(options)
        lines = self._dynamic_lines_generator(report, resolved)
        columns = resolved.get("columns") or []
        buf = io.BytesIO()
        workbook = xlsxwriter.Workbook(buf, {"in_memory": True})
        sheet_name = re.sub(r"[\[\]:*?/\\]", "", report.name or "Intrastat")[:31] or "Intrastat"
        worksheet = workbook.add_worksheet(sheet_name)
        title_fmt = workbook.add_format({"bold": True, "font_size": 14})
        header_fmt = workbook.add_format({"bold": True, "bg_color": "#E4E7EC", "border": 1})
        text_fmt = workbook.add_format({})
        bold_fmt = workbook.add_format({"bold": True})
        worksheet.write(0, 0, report.name or "Intrastat", title_fmt)
        worksheet.write(1, 0, resolved.get("date", {}).get("string", ""), text_fmt)
        for idx, col in enumerate(columns, start=1):
            worksheet.write(3, idx, col.get("name") or "", header_fmt)
        worksheet.write(3, 0, "", header_fmt)
        row_idx = 4
        for line in lines:
            fmt = bold_fmt if line.get("is_total") or line.get("is_section_bar") else text_fmt
            worksheet.write(row_idx, 0, line.get("name") or "", fmt)
            for idx, cell in enumerate(line.get("columns") or [], start=1):
                raw = cell.get("no_format")
                if isinstance(raw, (int, float)):
                    worksheet.write_number(row_idx, idx, float(raw), fmt)
                else:
                    worksheet.write(row_idx, idx, cell.get("name") or "", fmt)
            row_idx += 1
        worksheet.set_column(0, 0, 42)
        workbook.close()
        filename = re.sub(r"[^A-Za-z0-9_-]+", "_", report.name or "intrastat").strip("_").lower()
        return {
            "file_name": f"{filename}.xlsx",
            "file_content": buf.getvalue(),
            "file_type": "xlsx",
        }
