# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""AI fault diagnostics and assistant bridge for maintenance.request."""

from __future__ import annotations

import json
import re
from typing import Any

from markupsafe import Markup, escape
from odoo import fields, models
from odoo.tools import html2plaintext

DIAGNOSIS_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "summary": {"type": "string"},
        "probable_cause": {"type": "string"},
        "recommended_steps": {"type": "string"},
        "spare_parts_hint": {"type": "string"},
    },
    "required": ["summary", "probable_cause", "recommended_steps"],
}

DIAGNOSIS_SYSTEM_PROMPT = (
    "You are an industrial reliability and maintenance engineer. "
    "Review the equipment details, maintenance request notes, and prior failure history, "
    "then respond ONLY with valid JSON matching the requested schema. "
    "Use the same language as the maintenance request and avoid guessing unverified part numbers."
)


def parse_json_block(content: str, fallback_key: str) -> dict[str, Any]:
    text = (content or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text).strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return {fallback_key: text}
    return data if isinstance(data, dict) else {fallback_key: text}


class MaintenanceRequest(models.Model):
    _inherit = "maintenance.request"

    ai_diagnostic_summary = fields.Text(string="AI Diagnostic Summary", copy=False)
    ai_probable_cause = fields.Char(string="Probable Cause (AI)", copy=False)
    ai_recommended_steps = fields.Text(string="Troubleshooting Steps (AI)", copy=False)
    ai_spare_parts_hint = fields.Char(string="Suggested Spare Parts (AI)", copy=False)
    ai_last_diagnosed_at = fields.Datetime(
        string="Last AI Diagnosis", copy=False, readonly=True
    )

    def _build_ai_diagnosis_prompt(self) -> str:
        self.ensure_one()
        eq = self.equipment_id
        lines = [
            f"Request: {self.name} ({self.maintenance_type}, state={self.state})",
            (
                f"Equipment: {eq.display_name or '-'} | "
                f"Model: {eq.model or '-'} | Serial: {eq.serial_no or '-'}"
            ),
            (
                f"Category: {self.category_id.name or '-'} | "
                f"Team: {self.maintenance_team_id.name or '-'}"
            ),
            "",
            "Description:",
            html2plaintext(self.description or "").strip() or "(empty)",
        ]
        if eq:
            prior = self.search(
                [("equipment_id", "=", eq.id), ("id", "!=", self.id)],
                order="id desc",
                limit=5,
            )
            if prior:
                lines.append("\nRecent history for this equipment:")
                for req in prior:
                    lines.append(
                        f"- {req.name} ({req.maintenance_type}, "
                        f"{req.state}, closed={req.close_date or '-'})"
                    )
        return "\n".join(lines)

    def action_ai_diagnose(self):
        """Run AI fault diagnostics via Complete AI Gateway and record findings."""
        gateway = self.env["complete.ai.gateway"]
        for req in self:
            result = gateway.olg_chat(
                prompt=req._build_ai_diagnosis_prompt(),
                system_prompt=DIAGNOSIS_SYSTEM_PROMPT,
                schema=DIAGNOSIS_SCHEMA,
                res_model=req._name,
                res_id=req.id,
            )
            data = parse_json_block(result.get("content") or "", "summary")
            summary = str(data.get("summary") or "").strip()
            probable_cause = str(data.get("probable_cause") or "").strip()
            steps = str(data.get("recommended_steps") or "").strip()
            spare_parts = str(data.get("spare_parts_hint") or "").strip()
            req.write(
                {
                    "ai_diagnostic_summary": summary,
                    "ai_probable_cause": probable_cause,
                    "ai_recommended_steps": steps,
                    "ai_spare_parts_hint": spare_parts,
                    "ai_last_diagnosed_at": fields.Datetime.now(),
                }
            )
            note_lines = [Markup("<strong>%s</strong>") % escape(self.env._("AI Fault Diagnosis"))]
            if probable_cause:
                note_lines.append(
                    Markup("<br/><strong>%s:</strong> %s")
                    % (escape(self.env._("Probable Cause")), escape(probable_cause))
                )
            if summary:
                note_lines.append(Markup("<br/>%s") % escape(summary))
            req.message_post(
                body=Markup("<p>%s</p>") % Markup("").join(note_lines),
                subtype_xmlid="mail.mt_note",
            )
        return True

    def action_ai_open_assistant(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Maintenance AI Assistant"),
            "res_model": "complete.ai.assistant.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_res_model": self._name,
                "default_res_id": self.id,
                "default_post_as": "note",
            },
        }
