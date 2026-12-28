# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from markupsafe import Markup, escape
from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import SQL, format_date, format_datetime, formatLang, html_sanitize
from odoo.tools.image import image_data_uri

TAG_PALETTE = (
    ("#E9ECEF", "#343A40"),
    ("#FDE2E1", "#9B2226"),
    ("#FDEBD0", "#9C4A1A"),
    ("#FEF5D4", "#8A6D0B"),
    ("#DCEEFB", "#1D4E89"),
    ("#EDE0F5", "#5B2C6F"),
    ("#FADBD8", "#943126"),
    ("#D5F2EC", "#116466"),
    ("#E0E7FF", "#3730A3"),
    ("#FCE1F0", "#9D174D"),
    ("#DCFCE7", "#166534"),
    ("#EAE4FA", "#553C9A"),
)


def _resolve_relation_label(env, comodel, item):
    if not item:
        return ""
    if isinstance(item, models.BaseModel):
        return item.display_name or ""
    if isinstance(item, dict):
        return str(item.get("display_name") or item.get("name") or "")
    if isinstance(item, (list, tuple)) and len(item) >= 2:
        return str(item[1] or "")
    if isinstance(item, int) and comodel and comodel in env:
        return env[comodel].browse(item).display_name or ""
    return str(item)


def _build_tag_badges(entry, raw_val):
    catalog = {}
    for spec in entry.get("tags") or ():
        if len(spec) >= 3:
            catalog[spec[0]] = (spec[1], int(spec[2] or 0))
        elif len(spec) == 2:
            catalog[spec[0]] = (spec[1], 0)
    badges = []
    for key in raw_val or ():
        caption, idx = catalog.get(key, (str(key), 0))
        bg, fg = TAG_PALETTE[idx % len(TAG_PALETTE)]
        badges.append(
            {
                "id": key,
                "label": caption,
                "color": idx,
                "background": bg,
                "foreground": fg,
                "style": f"background-color: {bg}; color: {fg};",
            }
        )
    return badges


def _signature_data_uri(raw):
    if not raw:
        return False
    if isinstance(raw, str):
        return raw if raw.startswith("data:") else f"data:image/png;base64,{raw}"
    if isinstance(raw, (bytes, bytearray)) and raw.startswith(
        (b"iVBOR", b"/9j/", b"R0lG", b"UklG", b"PHN2")
    ):
        return f"data:image/png;base64,{raw.decode('ascii')}"
    return image_data_uri(raw)


def _apply_suffix(text_val, suffix):
    if text_val and suffix:
        return f"{text_val} {suffix}"
    return text_val


def _format_property_item(env, entry):
    kind = entry.get("type") or "char"
    label = entry.get("string") or ""
    raw = entry.get("value")
    suffix = entry.get("suffix") or ""

    if kind == "boolean":
        return {"type": kind, "name": label, "value": bool(raw), "readonly": True}
    if kind == "signature":
        return {
            "type": kind,
            "name": label,
            "value": raw or False,
            "data_uri": _signature_data_uri(raw),
        }
    if kind == "tags":
        return {"type": kind, "name": label, "value": _build_tag_badges(entry, raw)}
    if kind == "selection":
        mapping = {pair[0]: pair[1] for pair in (entry.get("selection") or ()) if len(pair) >= 2}
        chosen = mapping.get(raw, "") if raw not in (False, None, "") else ""
        return {"type": kind, "name": label, "value": escape(chosen) if chosen else ""}
    if kind == "float":
        rendered = formatLang(env, float(raw), digits=2) if raw not in (False, None, "") else ""
        return {"type": kind, "name": label, "value": _apply_suffix(rendered, suffix)}
    if kind == "integer":
        rendered = str(int(raw)) if raw not in (False, None, "") else ""
        return {"type": kind, "name": label, "value": _apply_suffix(rendered, suffix)}
    if kind == "monetary":
        curr = entry.get("currency")
        if isinstance(curr, int):
            curr = env["res.currency"].browse(curr)
        elif not curr or not isinstance(curr, models.BaseModel):
            curr = env.company.currency_id
        rendered = (
            formatLang(env, float(raw), currency_obj=curr) if raw not in (False, None, "") else ""
        )
        return {"type": kind, "name": label, "value": rendered}
    if kind == "date":
        return {"type": kind, "name": label, "value": format_date(env, raw) if raw else ""}
    if kind == "datetime":
        return {"type": kind, "name": label, "value": format_datetime(env, raw) if raw else ""}
    if kind == "many2one":
        text = _resolve_relation_label(env, entry.get("comodel"), raw)
        return {"type": kind, "name": label, "value": text}
    if kind == "many2many":
        comodel = entry.get("comodel")
        labels = [_resolve_relation_label(env, comodel, el) for el in (raw or ())]
        return {"type": kind, "name": label, "value": ", ".join(filter(None, labels))}
    if kind == "html":
        return {"type": kind, "name": label, "value": Markup(html_sanitize(raw)) if raw else ""}
    rendered = str(raw) if raw not in (False, None) else ""
    return {"type": kind, "name": label, "value": _apply_suffix(rendered, suffix)}


class WsTemplate(models.Model):
    _name = "worksheet.template"
    _description = "Worksheet Template"
    _order = "sequence, name"

    name = fields.Char("Name", required=True)
    sequence = fields.Integer("Sequence", default=10)
    active = fields.Boolean("Active", default=True)
    res_model = fields.Char("Host Model")
    worksheet_properties_definition = fields.PropertiesDefinition("Worksheet Fields")
    company_id = fields.Many2one(
        "res.company", "Company", domain=lambda rec: [("id", "in", rec.env.companies.ids)]
    )
    worksheet_count = fields.Integer("Worksheet Count", compute="_compute_worksheet_count")
    currency_id = fields.Many2one(
        "res.currency",
        "Currency",
        compute="_compute_currency_id",
        compute_sql="_compute_sql_currency_id",
        compute_sudo=True,
        default=lambda rec: rec.env.company.currency_id,
        store=True,
    )

    @api.model
    def _get_models_to_check_dict(self):
        return dict()

    @api.constrains("res_model")
    def _check_res_model_exists(self):
        ir_model = self.env["ir.model"].sudo()
        for template in self:
            if not template.res_model:
                continue
            exists = template.res_model in self.env and bool(
                ir_model.search_count([("model", "=", template.res_model)])
            )
            if not exists:
                raise ValidationError(
                    _(
                        "The specified host model '%s' is not registered in this database.",
                        template.res_model,
                    )
                )

    @api.depends("company_id", "company_id.currency_id")
    def _compute_currency_id(self):
        fallback = self.env.company.currency_id
        for template in self:
            template.currency_id = template.company_id.currency_id or fallback

    def _compute_sql_currency_id(self, table):
        """SQL counterpart of ``_compute_currency_id`` (R28): the template's company
        currency, coalesced with the environment company's currency."""
        return SQL(
            "COALESCE("
            "(SELECT c.currency_id FROM res_company c WHERE c.id = %s),"
            "%s::integer)",
            table.company_id,
            self.env.company.id,
        )

    def _compute_worksheet_count(self):
        registry_map = self._get_models_to_check_dict()
        for template in self:
            total = 0
            for target_name, _caption in registry_map.get(template.res_model, ()):
                if (
                    target_name in self.env
                    and "worksheet_template_id" in self.env[target_name]._fields
                ):
                    total += (
                        self.env[target_name]
                        .sudo()
                        .with_context(active_test=False)
                        .search_count([("worksheet_template_id", "=", template.id)])
                    )
            template.worksheet_count = total

    def _assert_company_compatibility(self, new_company_id):
        if not new_company_id:
            return
        company = self.env["res.company"].sudo().browse(new_company_id)
        registry_map = self._get_models_to_check_dict()
        for template in self:
            for target_name, caption in registry_map.get(template.res_model, ()):
                if target_name not in self.env:
                    continue
                target_model = self.env[target_name].sudo().with_context(active_test=False)
                if (
                    "worksheet_template_id" not in target_model._fields
                    or "company_id" not in target_model._fields
                ):
                    continue
                conflicts = target_model.search_count(
                    [
                        ("worksheet_template_id", "=", template.id),
                        ("company_id", "not in", (False, new_company_id)),
                    ]
                )
                if conflicts:
                    raise UserError(
                        _(
                            "Template '%(tpl)s' cannot be limited to company '%(comp)s' because "
                            "%(qty)s %(kind)s record(s) from another company reference it.",
                            tpl=template.name,
                            comp=company.display_name,
                            qty=conflicts,
                            kind=caption,
                        )
                    )

    def _read_formatted_properties(self, host_record):
        tpl = self.ensure_one() or self
        prop_field = host_record._fields["worksheet_properties"]
        stored = host_record.worksheet_properties
        entries = prop_field.convert_to_read(stored, host_record) or []
        defn_list = tpl.sudo().worksheet_properties_definition
        if not entries and defn_list:
            val_map = dict(stored._values if hasattr(stored, "_values") else (stored or {}))
            entries = [
                {**item, "value": val_map.get(item.get("name"), item.get("default"))}
                for item in defn_list
            ]
        curr = (
            host_record.currency_id
            or host_record.company_id.currency_id
            or host_record.env.company.currency_id
        )
        enriched = [
            {**entry, "currency": curr} if entry.get("type") == "monetary" else dict(entry)
            for entry in entries
        ]
        return tpl.format_props(enriched)

    def write(self, values):
        if "company_id" in values:
            self._assert_company_compatibility(values["company_id"])
        return super().write(values)

    @api.model
    def format_props(self, property_values):
        rows = []
        section_hidden = False
        for entry in property_values or ():
            if entry.get("definition_deleted"):
                continue
            if entry.get("type") == "separator":
                explicit = entry.get("value")
                section_hidden = (
                    explicit
                    if isinstance(explicit, bool)
                    else bool(entry.get("fold_by_default", False))
                )
                if not section_hidden:
                    rows.append(
                        {"type": "separator", "name": entry.get("string") or "", "value": ""}
                    )
                continue
            if section_hidden:
                continue
            rows.append(_format_property_item(self.env, entry))
        return rows
