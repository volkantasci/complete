# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""AI knowledge article summarization bridge for OCA document.page."""

from __future__ import annotations

from typing import Any

from markupsafe import Markup, escape
from odoo import fields, models
from odoo.exceptions import UserError
from odoo.tools import html2plaintext

from .text_extractor import parse_json_payload

ARTICLE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "summary": {"type": "string"},
        "key_takeaways": {"type": "string"},
    },
    "required": ["summary"],
}


class DocumentPageAi(models.Model):
    _inherit = "document.page"

    ai_summary = fields.Text(string="AI Article Summary", copy=False)
    ai_key_takeaways = fields.Text(string="Key Takeaways (AI)", copy=False)
    ai_last_analyzed_at = fields.Datetime(string="Last AI Summary", readonly=True, copy=False)

    def action_ai_summarize_article(self):
        gateway = self.env["complete.ai.gateway"]
        for page in self:
            body = html2plaintext(page.content or "").strip()
            if not body:
                raise UserError(
                    self.env._("Knowledge page '%s' has no content to summarize.", page.name)
                )
            prompt = (
                f"Article Title: {page.name}\n"
                f"Category: {page.parent_id.name or '-'}\n\n"
                f"Article Body:\n{body[:12000]}"
            )
            result = gateway.olg_chat(
                prompt=prompt,
                system_prompt=(
                    "Summarize this internal knowledge base article concisely and extract "
                    "actionable bullet takeaways in the same language. "
                    "Respond ONLY with JSON matching the schema."
                ),
                schema=ARTICLE_SCHEMA,
                res_model=page._name,
                res_id=page.id,
            )
            data = parse_json_payload(result.get("content") or "", "summary")
            summary = str(data.get("summary") or "").strip()
            takeaways = str(data.get("key_takeaways") or "").strip()
            page.write(
                {
                    "ai_summary": summary,
                    "ai_key_takeaways": takeaways,
                    "ai_last_analyzed_at": fields.Datetime.now(),
                }
            )
            page.message_post(
                body=Markup("<p><strong>%s</strong><br/>%s</p>")
                % (escape(self.env._("AI Knowledge Summary")), escape(summary)),
                subtype_xmlid="mail.mt_note",
            )
        return True

    def action_ai_open_assistant(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Knowledge AI Assistant"),
            "res_model": "complete.ai.assistant.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_res_model": self._name,
                "default_res_id": self.id,
                "default_post_as": "note",
            },
        }
