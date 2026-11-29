# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""AI lead qualification and next-best-action copilot for crm.lead."""

from __future__ import annotations

import json
import re
from typing import Any

from markupsafe import Markup, escape
from odoo import fields, models
from odoo.tools import html2plaintext

LEAD_QUALIFY_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "score": {"type": "number"},
        "rationale": {"type": "string"},
        "next_action": {"type": "string"},
    },
    "required": ["score", "rationale", "next_action"],
}


def decode_ai_json(content: str, fallback_key: str) -> dict[str, Any]:
    text = (content or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text).strip()
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return {fallback_key: text}
    return parsed if isinstance(parsed, dict) else {fallback_key: text}


class CrmLeadGrowthAi(models.Model):
    _inherit = "crm.lead"

    ai_fit_score = fields.Float(string="AI Qualification Score", copy=False)
    ai_rationale = fields.Text(string="AI Deal Analysis", copy=False)
    ai_next_action = fields.Text(string="Recommended Next Action (AI)", copy=False)
    ai_last_scored_at = fields.Datetime(string="Last AI Scoring", readonly=True, copy=False)

    def action_ai_qualify_lead(self):
        gateway = self.env["complete.ai.gateway"]
        for lead in self:
            notes = html2plaintext(lead.description or "").strip()
            prompt = (
                f"Opportunity: {lead.name} | Type: {lead.type}\n"
                f"Stage: {lead.stage_id.name or '-'} | "
                f"Expected Revenue: {lead.expected_revenue}\n"
                f"Partner: {lead.partner_id.name or lead.partner_name or '-'} | "
                f"Priority: {lead.priority}\n\n"
                f"Notes:\n{notes or '(none)'}"
            )
            result = gateway.olg_chat(
                prompt=prompt,
                system_prompt=(
                    "You are a B2B revenue operations analyst. Score this CRM opportunity "
                    "from 0 to 100, explain key strengths/gaps, and recommend the next best "
                    "sales action. Respond ONLY with JSON matching the schema."
                ),
                schema=LEAD_QUALIFY_SCHEMA,
                res_model=lead._name,
                res_id=lead.id,
            )
            data = decode_ai_json(result.get("content") or "", "rationale")
            raw_score = data.get("score", 0.0)
            try:
                score = max(0.0, min(100.0, float(raw_score)))
            except (TypeError, ValueError):
                score = 0.0
            rationale = str(data.get("rationale") or "").strip()
            next_action = str(data.get("next_action") or "").strip()
            lead.write(
                {
                    "ai_fit_score": score,
                    "ai_rationale": rationale,
                    "ai_next_action": next_action,
                    "ai_last_scored_at": fields.Datetime.now(),
                }
            )
            lead.message_post(
                body=Markup("<p><strong>%s (%.0f/100)</strong><br/>%s</p>")
                % (
                    escape(self.env._("AI Lead Qualification")),
                    score,
                    escape(next_action or rationale),
                ),
                subtype_xmlid="mail.mt_note",
            )
        return True
