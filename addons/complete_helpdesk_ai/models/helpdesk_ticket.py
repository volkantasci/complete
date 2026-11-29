# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""AI triage and draft customer reply bridge for OCA helpdesk.ticket."""

from __future__ import annotations

import json
import re
from typing import Any

from markupsafe import Markup, escape
from odoo import _, fields, models
from odoo.exceptions import UserError
from odoo.tools import html2plaintext

TRIAGE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "summary": {"type": "string"},
        "suggested_priority": {"type": ["string", "null"], "enum": ["0", "1", "2", "3", None]},
        "suggested_category": {"type": ["string", "null"]},
        "suggested_team": {"type": ["string", "null"]},
        "draft_reply": {"type": "string"},
    },
    "required": ["summary", "draft_reply"],
}

TRIAGE_SYSTEM_PROMPT = (
    "You are a senior customer support triage assistant. Analyze the ticket details "
    "and conversation, then respond ONLY with valid JSON matching the requested schema. "
    "Write the summary and draft_reply in the same language as the customer ticket. "
    "Do not invent order numbers, commitments, or refund approvals."
)


def _parse_json_reply(content: str) -> dict[str, Any]:
    text = (content or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text).strip()
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return {"summary": text, "draft_reply": text}
    return parsed if isinstance(parsed, dict) else {"summary": text, "draft_reply": text}


class HelpdeskTicket(models.Model):
    _inherit = "helpdesk.ticket"

    ai_summary = fields.Text(string="AI Triage Summary", copy=False)
    ai_draft_reply = fields.Text(string="AI Draft Reply", copy=False)
    ai_last_triage_date = fields.Datetime(string="Last AI Triage", copy=False, readonly=True)

    def _ai_build_ticket_prompt(self) -> str:
        self.ensure_one()
        categories = self.env["helpdesk.ticket.category"].search(
            ["|", ("company_id", "=", False), ("company_id", "=", self.company_id.id)],
            limit=50,
        )
        teams = self.env["helpdesk.ticket.team"].search(
            ["|", ("company_id", "=", False), ("company_id", "=", self.company_id.id)],
            limit=50,
        )
        lines = [
            f"Ticket: {self.number} — {self.name}",
            f"Customer: {self.partner_id.display_name or self.partner_name or '-'}",
            f"Stage: {self.stage_id.name or '-'} | Priority: {self.priority}",
            f"Current Team: {self.team_id.name or '-'} | Category: {self.category_id.name or '-'}",
            f"Available Categories: {', '.join(categories.mapped('name')) or 'None'}",
            f"Available Teams: {', '.join(teams.mapped('name')) or 'None'}",
            "",
            "Description:",
            html2plaintext(self.description or "").strip() or "(empty)",
        ]
        recent_msgs = self.message_ids.filtered(lambda m: m.body)[:8]
        if recent_msgs:
            lines.append("\nRecent messages:")
            for msg in reversed(recent_msgs):
                author = msg.author_id.display_name or _("System")
                text = html2plaintext(msg.body or "").strip()
                if text:
                    lines.append(f"- {author}: {text[:500]}")
        return "\n".join(lines)

    def action_ai_triage(self):
        """Run AI triage via Complete AI Gateway and populate summary/draft/suggestions."""
        gateway = self.env["complete.ai.gateway"]
        Category = self.env["helpdesk.ticket.category"]
        Team = self.env["helpdesk.ticket.team"]
        for ticket in self:
            prompt = ticket._ai_build_ticket_prompt()
            result = gateway.olg_chat(
                prompt=prompt,
                system_prompt=TRIAGE_SYSTEM_PROMPT,
                schema=TRIAGE_SCHEMA,
                res_model=ticket._name,
                res_id=ticket.id,
            )
            data = _parse_json_reply(result.get("content") or "")
            summary = str(data.get("summary") or "").strip()
            draft_reply = str(data.get("draft_reply") or "").strip()
            vals: dict[str, Any] = {
                "ai_summary": summary,
                "ai_draft_reply": draft_reply,
                "ai_last_triage_date": fields.Datetime.now(),
            }
            applied: list[str] = []

            suggested_prio = str(data.get("suggested_priority") or "").strip()
            if suggested_prio in {"0", "1", "2", "3"} and ticket.priority in (False, "0", "1"):
                if suggested_prio != ticket.priority:
                    vals["priority"] = suggested_prio
                    applied.append(_("Priority → %s", suggested_prio))

            suggested_cat = str(data.get("suggested_category") or "").strip()
            if suggested_cat and not ticket.category_id:
                cat = Category.search(
                    [
                        ("name", "=ilike", suggested_cat),
                        "|",
                        ("company_id", "=", False),
                        ("company_id", "=", ticket.company_id.id),
                    ],
                    limit=1,
                )
                if cat:
                    vals["category_id"] = cat.id
                    applied.append(_("Category → %s", cat.name))

            suggested_team = str(data.get("suggested_team") or "").strip()
            if suggested_team and not ticket.team_id:
                team = Team.search(
                    [
                        ("name", "=ilike", suggested_team),
                        "|",
                        ("company_id", "=", False),
                        ("company_id", "=", ticket.company_id.id),
                    ],
                    limit=1,
                )
                if team:
                    vals["team_id"] = team.id
                    applied.append(_("Team → %s", team.name))

            ticket.write(vals)

            note_parts = [Markup("<strong>%s</strong>") % escape(_("AI Triage Summary"))]
            if summary:
                note_parts.append(escape(summary))
            if applied:
                note_parts.append(escape(_("Applied: %s", ", ".join(applied))))
            body = Markup("<p>%s</p>") % Markup("<br/>").join(note_parts)
            ticket.message_post(body=body, subtype_xmlid="mail.mt_note")
        return True

    def action_ai_post_draft_reply(self):
        """Post the reviewed AI draft reply to the customer chatter thread."""
        self.ensure_one()
        draft = (self.ai_draft_reply or "").strip()
        if not draft:
            raise UserError(_("Generate or enter an AI draft reply before sending."))
        escaped_lines = Markup("<br/>").join(escape(line) for line in draft.splitlines())
        self.message_post(
            body=Markup("<p>%s</p>") % escaped_lines,
            subtype_xmlid="mail.mt_comment",
        )
        self.write({"ai_draft_reply": False})
        return True

    def action_ai_open_assistant(self):
        """Open the interactive Complete AI Assistant pre-linked to this ticket."""
        self.ensure_one()
        prompt = self.env.ref("complete_ai_gateway.prompt_draft_reply", raise_if_not_found=False)
        ctx = {
            "default_res_model": self._name,
            "default_res_id": self.id,
            "default_post_as": "comment",
        }
        if prompt:
            ctx["default_prompt_id"] = prompt.id
            ctx["default_system_prompt"] = prompt.system_prompt
        return {
            "type": "ir.actions.act_window",
            "name": _("Ticket AI Assistant"),
            "res_model": "complete.ai.assistant.wizard",
            "view_mode": "form",
            "target": "new",
            "context": ctx,
        }
