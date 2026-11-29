# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""AI schema architect and automation drafter for Complete Studio."""

from __future__ import annotations

import json
import re
from typing import Any

from odoo import Command, fields, models
from odoo.addons.complete_studio.models.studio_app import STUDIO_FIELD_TYPES
from odoo.exceptions import UserError

VALID_TTYPES = {k for k, _lbl in STUDIO_FIELD_TYPES}

APP_DESIGN_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "name": {"type": "string"},
        "technical_slug": {"type": "string"},
        "use_chatter": {"type": "boolean"},
        "fields": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "label": {"type": "string"},
                    "slug": {"type": "string"},
                    "ttype": {"type": "string"},
                    "required": {"type": "boolean"},
                    "show_in_list": {"type": "boolean"},
                    "selection_options": {"type": "string"},
                    "relation_model": {"type": "string"},
                },
                "required": ["label", "slug", "ttype"],
            },
        },
    },
    "required": ["fields"],
}

EXTENSION_DESIGN_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "section_title": {"type": "string"},
        "fields": APP_DESIGN_SCHEMA["properties"]["fields"],
    },
    "required": ["fields"],
}

AUTOMATION_DESIGN_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "trigger": {"type": "string"},
        "filter_domain": {"type": "string"},
        "action_kind": {"type": "string"},
        "note_summary": {"type": "string"},
        "note_body": {"type": "string"},
    },
    "required": ["trigger", "action_kind"],
}


def parse_studio_json(content: str) -> dict[str, Any]:
    text = (content or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text).strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise UserError(f"AI returned invalid JSON blueprint: {exc}") from exc
    if not isinstance(data, dict):
        raise UserError("AI blueprint must be a JSON object.")
    return data


def build_field_commands(raw_fields: list[dict[str, Any]], env) -> list:
    cmds = []
    for idx, item in enumerate(raw_fields or [], 1):
        ttype = str(item.get("ttype") or "char").strip().lower()
        if ttype not in VALID_TTYPES:
            ttype = "char"
        rel_model = str(item.get("relation_model") or "").strip()
        if ttype == "many2one" and (not rel_model or rel_model not in env):
            ttype = "char"
            rel_model = ""
        cmds.append(
            Command.create(
                {
                    "sequence": idx * 10,
                    "label": str(item.get("label") or f"Field {idx}").strip(),
                    "slug": str(item.get("slug") or f"field_{idx}").strip(),
                    "ttype": ttype,
                    "required": bool(item.get("required", False)),
                    "show_in_list": bool(item.get("show_in_list", True)),
                    "selection_options": str(item.get("selection_options") or "").strip(),
                    "relation_model": rel_model,
                }
            )
        )
    return cmds


class CompleteStudioAppAi(models.Model):
    _inherit = "complete.studio.app"

    ai_prompt = fields.Text(
        string="Describe Your App (AI)",
        help="Describe the custom business app and fields you want AI to design.",
    )

    def action_ai_design_app(self):
        gateway = self.env["complete.ai.gateway"]
        for app in self:
            if app.state == "published":
                raise UserError(self.env._("Unpublish the app before regenerating its schema."))
            brief = (app.ai_prompt or app.description or app.name or "").strip()
            if not brief:
                raise UserError(self.env._("Enter an app description for AI to design."))
            result = gateway.olg_chat(
                prompt=f"Design an Odoo 20 custom application for:\n{brief}",
                system_prompt=(
                    "You are an Odoo 20 data architect. Return ONLY JSON matching the schema. "
                    "Allowed ttype values: char, text, html, integer, float, boolean, date, "
                    "datetime, selection, many2one. For selection include selection_options "
                    "as 'key:Label, ...'. Keep slugs short lowercase ASCII."
                ),
                schema=APP_DESIGN_SCHEMA,
                res_model=app._name,
                res_id=app.id,
            )
            data = parse_studio_json(result.get("content") or "")
            field_cmds = build_field_commands(data.get("fields") or [], self.env)
            vals = {"field_ids": [Command.clear(), *field_cmds]}
            if data.get("name") and not app.name:
                vals["name"] = str(data["name"]).strip()
            if data.get("technical_slug") and not app.technical_slug:
                vals["technical_slug"] = str(data["technical_slug"]).strip()
            if "use_chatter" in data:
                vals["use_chatter"] = bool(data["use_chatter"])
            app.write(vals)
            app.message_post(
                body=self.env._("AI generated %s schema field(s).", len(field_cmds)),
                subtype_xmlid="mail.mt_note",
            )
        return True


class CompleteStudioExtensionAi(models.Model):
    _inherit = "complete.studio.extension"

    ai_prompt = fields.Text(
        string="Describe Custom Fields (AI)",
        help="Describe what additional fields should be added to Target Model.",
    )

    def action_ai_suggest_fields(self):
        gateway = self.env["complete.ai.gateway"]
        for ext in self:
            brief = (ext.ai_prompt or ext.name or "").strip()
            if not brief:
                raise UserError(self.env._("Describe the extension fields for AI first."))
            result = gateway.olg_chat(
                prompt=(
                    f"Target Odoo model: {ext.model_name} ({ext.model_id.name})\n"
                    f"Extension requirement:\n{brief}"
                ),
                system_prompt=(
                    "You are an Odoo 20 functional architect. Suggest custom x_* fields "
                    "for the target model and return ONLY JSON matching the schema."
                ),
                schema=EXTENSION_DESIGN_SCHEMA,
                res_model=ext._name,
                res_id=ext.id,
            )
            data = parse_studio_json(result.get("content") or "")
            field_cmds = build_field_commands(data.get("fields") or [], self.env)
            vals = {"field_ids": [Command.clear(), *field_cmds]}
            if data.get("section_title"):
                vals["section_title"] = str(data["section_title"]).strip()
            ext.write(vals)
        return True


class CompleteStudioAutomationAi(models.Model):
    _inherit = "complete.studio.automation"

    ai_prompt = fields.Text(
        string="Describe Automation Rule (AI)",
        help="Describe when and what should happen automatically.",
    )

    def action_ai_draft_automation(self):
        gateway = self.env["complete.ai.gateway"]
        valid_triggers = {"on_create", "on_create_or_write", "on_archive", "on_unarchive"}
        valid_actions = {"post_note", "schedule_activity"}
        for rule in self:
            brief = (rule.ai_prompt or rule.name or "").strip()
            if not brief:
                raise UserError(self.env._("Describe the automation rule first."))
            result = gateway.olg_chat(
                prompt=f"Target model: {rule.model_name}\nRequirement:\n{brief}",
                system_prompt=(
                    "Translate the business automation requirement into JSON with trigger "
                    "(on_create|on_create_or_write|on_archive|on_unarchive), filter_domain, "
                    "action_kind (post_note|schedule_activity), note_summary, note_body."
                ),
                schema=AUTOMATION_DESIGN_SCHEMA,
                res_model=rule._name,
                res_id=rule.id,
            )
            data = parse_studio_json(result.get("content") or "")
            trigger = data.get("trigger")
            action_kind = data.get("action_kind")
            rule.write(
                {
                    "trigger": trigger if trigger in valid_triggers else "on_create_or_write",
                    "filter_domain": str(data.get("filter_domain") or "[]").strip(),
                    "action_kind": action_kind if action_kind in valid_actions else "post_note",
                    "note_summary": str(data.get("note_summary") or rule.name).strip(),
                    "note_body": str(data.get("note_body") or brief).strip(),
                }
            )
        return True
