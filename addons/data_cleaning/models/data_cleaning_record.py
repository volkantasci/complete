# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models

from .data_cleaning_model import _resolve_record_country
from .data_cleaning_rule import apply_cleaning_rules


def _reveal_whitespace(text):
    return (text or "").replace(" ", "\u00a0").replace("\t", "\u00a0\u00a0\u00a0\u00a0")


class DcRecord(models.Model):
    _name = "data_cleaning.record"
    _description = "Field Cleaning Suggestion"
    _order = "id desc"

    active = fields.Boolean(string="Active", default=True)
    name = fields.Char(string="Record Name", compute="_compute_preview")
    cleaning_model_id = fields.Many2one(
        comodel_name="data_cleaning.model",
        string="Cleaning Rule",
        required=True,
        index=True,
        ondelete="cascade",
    )
    res_model_id = fields.Many2one(
        comodel_name="ir.model",
        string="Model",
        related="cleaning_model_id.res_model_id",
        store=True,
        readonly=True,
    )
    res_model_name = fields.Char(
        string="Model Name",
        related="cleaning_model_id.res_model_name",
        store=True,
        readonly=True,
    )
    res_id = fields.Many2oneReference(
        string="Record ID",
        model_field="res_model_name",
        index=True,
    )
    field_id = fields.Many2one(
        comodel_name="ir.model.fields",
        string="Field",
        required=True,
        index=True,
        ondelete="cascade",
    )
    field_name = fields.Char(string="Field Technical Name", related="field_id.name")
    rule_ids = fields.Many2many(
        comodel_name="data_cleaning.rule",
        string="Applied Rules",
        required=True,
        ondelete="cascade",
    )
    current_value = fields.Char(string="Current", compute="_compute_preview")
    suggested_value = fields.Char(string="Suggested", compute="_compute_preview")
    suggested_value_display = fields.Char(string="Suggested Display", compute="_compute_preview")
    action = fields.Char(string="Action", compute="_compute_preview")
    country_id = fields.Many2one(
        comodel_name="res.country",
        string="Country",
        compute="_compute_scope_fields",
        store=True,
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        compute="_compute_scope_fields",
        store=True,
    )

    @api.depends("res_model_name", "res_id")
    def _compute_scope_fields(self):
        for row in self:
            if not row.res_model_name or row.res_model_name not in self.env or not row.res_id:
                row.country_id = False
                row.company_id = False
                continue
            target = (
                self.env[row.res_model_name]
                .sudo()
                .with_context(active_test=False)
                .browse(row.res_id)
                .exists()
            )
            if not target:
                row.country_id = False
                row.company_id = False
                continue
            row.company_id = target.company_id.id if "company_id" in target._fields else False
            row.country_id = _resolve_record_country(self.env, target).id

    @api.depends("res_model_name", "res_id", "field_name", "rule_ids", "country_id")
    def _compute_preview(self):
        for row in self:
            ordered_rules = row.rule_ids.sorted("sequence")
            row.action = ", ".join(filter(None, ordered_rules.mapped("action_display")))
            if not row.res_model_name or row.res_model_name not in self.env or not row.res_id:
                row.name = _("(Deleted Record #%s)", row.res_id or 0)
                row.current_value = ""
                row.suggested_value = ""
                row.suggested_value_display = ""
                continue
            target = (
                self.env[row.res_model_name]
                .sudo()
                .with_context(active_test=False)
                .browse(row.res_id)
                .exists()
            )
            if not target or not row.field_name or row.field_name not in target._fields:
                row.name = _("(Deleted Record #%s)", row.res_id or 0)
                row.current_value = ""
                row.suggested_value = ""
                row.suggested_value_display = ""
                continue
            raw = str(target[row.field_name] or "")
            country = row.country_id or _resolve_record_country(self.env, target)
            cleaned = apply_cleaning_rules(raw, ordered_rules, country=country)
            has_trim = any(r.action == "trim" for r in ordered_rules)
            row.name = target.display_name or str(target.id)
            row.current_value = _reveal_whitespace(raw) if has_trim else raw
            row.suggested_value = cleaned
            row.suggested_value_display = cleaned

    def action_validate(self):
        for row in self:
            if row.res_model_name not in self.env or not row.res_id:
                continue
            target = (
                self.env[row.res_model_name]
                .sudo()
                .with_context(active_test=False)
                .browse(row.res_id)
                .exists()
            )
            if target and row.field_name in target._fields:
                target.write({row.field_name: row.suggested_value})
        self.unlink()
        return True

    def action_discard(self):
        self.write({"active": False})
        return True

    def action_undiscard(self):
        self.with_context(active_test=False).write({"active": True})
        return True
