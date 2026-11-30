# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import re
from collections import defaultdict

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools.safe_eval import safe_eval


def _normalize_field_value(value, action_type):
    """Apply deterministic text/phone normalization rules."""
    text = str(value or "")
    if action_type == "trim":
        return " ".join(text.split())
    if action_type == "title_case":
        return " ".join(text.split()).title()
    if action_type == "upper":
        return " ".join(text.split()).upper()
    if action_type == "lower":
        return " ".join(text.split()).lower()
    if action_type == "phone_clean":
        cleaned = re.sub(r"[^\d+]", "", text)
        return cleaned
    return text


class CompleteCleaningRule(models.Model):
    _name = "complete.cleaning.rule"
    _description = "Field Cleaning & Deduplication Rule"
    _order = "name, id"

    name = fields.Char(string="Rule Name", required=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        default=lambda self: self.env.company,
    )
    res_model_id = fields.Many2one(
        comodel_name="ir.model",
        string="Target Model",
        required=True,
        ondelete="cascade",
        domain=[("transient", "=", False)],
    )
    res_model_name = fields.Char(related="res_model_id.model", store=True, readonly=True)
    field_id = fields.Many2one(
        comodel_name="ir.model.fields",
        string="Field",
        required=True,
        ondelete="cascade",
        domain="[('model_id', '=', res_model_id), ('ttype', 'in', ('char', 'text'))]",
    )
    field_name = fields.Char(related="field_id.name", store=True, readonly=True)
    domain = fields.Char(string="Filter Domain", default="[]")
    action_type = fields.Selection(
        selection=[
            ("trim", "Trim & Collapse Whitespace"),
            ("title_case", "Title Case"),
            ("upper", "UPPERCASE"),
            ("lower", "lowercase"),
            ("phone_clean", "Normalize Phone Digits"),
            ("duplicate_check", "Detect Duplicates (Archive/Merge)"),
        ],
        string="Cleaning Action",
        default="trim",
        required=True,
    )
    suggestion_ids = fields.One2many(
        comodel_name="complete.cleaning.record",
        inverse_name="rule_id",
        string="Suggestions",
    )
    pending_count = fields.Integer(compute="_compute_pending_count", string="Pending")

    @api.depends("suggestion_ids.state")
    def _compute_pending_count(self):
        for rule in self:
            rule.pending_count = len(rule.suggestion_ids.filtered(lambda r: r.state == "pending"))

    def action_scan_cleaning(self):
        """Scan target model records and generate cleaning or deduplication suggestions."""
        Suggestion = self.env["complete.cleaning.record"]
        created_count = 0
        for rule in self:
            model_name = rule.res_model_name
            fname = rule.field_name
            if not model_name or not fname or model_name not in self.env:
                continue
            Target = self.env[model_name]
            try:
                dom = list(safe_eval(rule.domain or "[]"))
            except Exception as exc:
                raise UserError(
                    self.env._("Invalid domain on cleaning rule '%s': %s", rule.name, exc)
                ) from exc
            records = Target.search(dom, order="id asc", limit=500)
            existing_keys = set(
                Suggestion.search([
                    ("rule_id", "=", rule.id),
                    ("state", "in", ("pending", "discarded")),
                ]).mapped("res_id")
            )

            if rule.action_type == "duplicate_check":
                buckets = defaultdict(list)
                for rec in records:
                    raw = (rec[fname] or "").strip().lower()
                    if raw:
                        buckets[raw].append(rec)
                for _key, group in buckets.items():
                    if len(group) < 2:
                        continue
                    master = group[0]
                    for dup in group[1:]:
                        if dup.id in existing_keys:
                            continue
                        Suggestion.create({
                            "rule_id": rule.id,
                            "company_id": rule.company_id.id or self.env.company.id,
                            "res_model_name": model_name,
                            "res_id": dup.id,
                            "res_name": dup.display_name or str(dup.id),
                            "master_res_id": master.id,
                            "master_res_name": master.display_name or str(master.id),
                            "current_value": str(dup[fname] or ""),
                            "suggested_value": self.env._(
                                "Duplicate of #%d (%s)", master.id, master.display_name
                            ),
                        })
                        created_count += 1
            else:
                for rec in records:
                    if rec.id in existing_keys:
                        continue
                    raw = rec[fname]
                    if not raw:
                        continue
                    suggested = _normalize_field_value(raw, rule.action_type)
                    if suggested != raw:
                        Suggestion.create({
                            "rule_id": rule.id,
                            "company_id": rule.company_id.id or self.env.company.id,
                            "res_model_name": model_name,
                            "res_id": rec.id,
                            "res_name": rec.display_name or str(rec.id),
                            "current_value": str(raw),
                            "suggested_value": suggested,
                        })
                        created_count += 1
        return created_count


class CompleteCleaningRecord(models.Model):
    _name = "complete.cleaning.record"
    _description = "Data Cleaning & Deduplication Suggestion"
    _order = "create_date desc, id desc"

    rule_id = fields.Many2one(
        comodel_name="complete.cleaning.rule",
        string="Cleaning Rule",
        required=True,
        ondelete="cascade",
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        default=lambda self: self.env.company,
        required=True,
    )
    res_model_name = fields.Char(string="Model", required=True, readonly=True)
    res_id = fields.Integer(string="Record ID", required=True, readonly=True)
    res_name = fields.Char(string="Record", required=True, readonly=True)
    master_res_id = fields.Integer(string="Master Record ID", readonly=True)
    master_res_name = fields.Char(string="Master Record", readonly=True)
    action_type = fields.Selection(related="rule_id.action_type", readonly=True)
    current_value = fields.Char(string="Current Value", readonly=True)
    suggested_value = fields.Char(string="Suggested Change", readonly=True)
    state = fields.Selection(
        selection=[
            ("pending", "Pending"),
            ("applied", "Applied"),
            ("discarded", "Discarded"),
        ],
        string="Status",
        default="pending",
        required=True,
    )

    def action_apply(self):
        """Apply field normalization or merge/archive duplicate into master."""
        for item in self.filtered(lambda r: r.state == "pending"):
            if item.res_model_name not in self.env:
                item.state = "applied"
                continue
            Model = self.env[item.res_model_name]
            target = Model.browse(item.res_id).exists()
            if not target:
                item.state = "applied"
                continue
            if item.rule_id.action_type == "duplicate_check":
                master = Model.browse(item.master_res_id).exists() if item.master_res_id else Model
                if master and hasattr(master, "message_post"):
                    master.message_post(
                        body=self.env._(
                            "Merged/archived duplicate record %s (#%d).",
                            target.display_name,
                            target.id,
                        )
                    )
                if "active" in target._fields:
                    target.write({"active": False})
                else:
                    target.unlink()
            else:
                target.write({item.rule_id.field_name: item.suggested_value})
            item.state = "applied"
        return True

    def action_discard(self):
        self.filtered(lambda r: r.state == "pending").write({"state": "discarded"})
        return True
