# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""AI root-cause and CAPA bridge for standalone quality.check."""

from __future__ import annotations

from typing import Any

from markupsafe import Markup, escape
from odoo import fields, models

from .maintenance_request import parse_json_block

CAPA_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "summary": {"type": "string"},
        "root_cause": {"type": "string"},
        "capa_plan": {"type": "string"},
    },
    "required": ["summary", "root_cause", "capa_plan"],
}

CAPA_SYSTEM_PROMPT = (
    "You are a manufacturing quality assurance engineer specialized in ISO 9001 CAPA. "
    "Inspect the quality control check results and respond ONLY with valid JSON matching "
    "the requested schema. Focus on actionable containment, root-cause verification, and "
    "corrective actions."
)


class QualityCheckAi(models.Model):
    _inherit = "quality.check"

    ai_quality_summary = fields.Text(string="AI Quality Summary", copy=False)
    ai_root_cause_hint = fields.Char(string="Root Cause Hypothesis (AI)", copy=False)
    ai_capa_plan = fields.Text(string="CAPA Action Plan (AI)", copy=False)
    ai_last_analyzed_at = fields.Datetime(string="Last AI Analysis", copy=False, readonly=True)

    def _build_ai_quality_prompt(self) -> str:
        self.ensure_one()
        lines = [
            (
                f"Quality Check: {self.name} | Title: {self.title or '-'} "
                f"| Status: {self.quality_state}"
            ),
            f"Product: {self.product_id.display_name or '-'} | Type: {self.test_type or '-'}",
            f"Control Point: {self.point_id.display_name or '-'}",
        ]
        if self.test_type == "measure":
            tol = (
                f"{self.point_id.tolerance_min}..{self.point_id.tolerance_max}"
                if self.point_id
                else "-"
            )
            lines.append(f"Measurement: {self.measure} {self.norm_unit or ''} (allowed: {tol})")
        if self.additional_note:
            lines.append(f"\nInspector notes: {self.additional_note}")
        return "\n".join(lines)

    def action_ai_analyze_quality(self):
        """Analyze quality check results via Complete AI Gateway and draft CAPA actions."""
        gateway = self.env["complete.ai.gateway"]
        for check in self:
            result = gateway.olg_chat(
                prompt=check._build_ai_quality_prompt(),
                system_prompt=CAPA_SYSTEM_PROMPT,
                schema=CAPA_SCHEMA,
                res_model=check._name,
                res_id=check.id,
            )
            data = parse_json_block(result.get("content") or "", "summary")
            summary = str(data.get("summary") or "").strip()
            root_cause = str(data.get("root_cause") or "").strip()
            capa = str(data.get("capa_plan") or "").strip()
            check.write(
                {
                    "ai_quality_summary": summary,
                    "ai_root_cause_hint": root_cause,
                    "ai_capa_plan": capa,
                    "ai_last_analyzed_at": fields.Datetime.now(),
                }
            )
            body = Markup("<p><strong>%s</strong><br/><strong>%s:</strong> %s<br/>%s</p>") % (
                escape(self.env._("AI Quality & CAPA Analysis")),
                escape(self.env._("Root Cause")),
                escape(root_cause or "-"),
                escape(summary),
            )
            check.message_post(body=body, subtype_xmlid="mail.mt_note")
        return True

    def action_ai_open_assistant(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Quality AI Assistant"),
            "res_model": "complete.ai.assistant.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_res_model": self._name,
                "default_res_id": self.id,
                "default_post_as": "note",
            },
        }
