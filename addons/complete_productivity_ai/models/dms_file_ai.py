# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""AI document summarization and Q&A bridge for OCA dms.file."""

from __future__ import annotations

from typing import Any

from markupsafe import Markup, escape
from odoo import fields, models
from odoo.exceptions import UserError

from .text_extractor import extract_document_text, parse_json_payload

DMS_SUMMARY_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "summary": {"type": "string"},
        "key_entities": {"type": "string"},
    },
    "required": ["summary"],
}

DMS_QA_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "answer": {"type": "string"},
        "citations": {"type": "string"},
    },
    "required": ["answer"],
}


class DmsFileAi(models.Model):
    _inherit = "dms.file"

    ai_summary = fields.Text(string="AI Document Summary", copy=False)
    ai_key_entities = fields.Char(string="Key Entities & Topics (AI)", copy=False)
    ai_question = fields.Char(string="Ask AI About Document", copy=False)
    ai_answer = fields.Text(string="AI Answer", copy=False)
    ai_last_analyzed_at = fields.Datetime(string="Last AI Analysis", readonly=True, copy=False)

    def _extract_ai_text(self) -> str:
        self.ensure_one()
        return extract_document_text(
            self.content,
            filename=self.name or "",
            mimetype=self.mimetype or "",
        )

    def action_ai_summarize(self):
        gateway = self.env["complete.ai.gateway"]
        for doc in self:
            body = doc._extract_ai_text()
            if not body:
                raise UserError(
                    self.env._("Document '%s' has no extractable text content.", doc.name)
                )
            prompt = (
                f"Document: {doc.name} (MIME: {doc.mimetype or 'unknown'})\n"
                f"Directory: {doc.directory_id.complete_name or '-'}\n\n"
                f"Content:\n{body}"
            )
            result = gateway.olg_chat(
                prompt=prompt,
                system_prompt=(
                    "Summarize the enterprise document concisely in the document's language "
                    "and list key entities (parties, dates, amounts, references). "
                    "Respond ONLY with JSON matching the schema."
                ),
                schema=DMS_SUMMARY_SCHEMA,
                res_model=doc._name,
                res_id=doc.id,
            )
            data = parse_json_payload(result.get("content") or "", "summary")
            summary = str(data.get("summary") or "").strip()
            entities = str(data.get("key_entities") or "").strip()
            doc.write(
                {
                    "ai_summary": summary,
                    "ai_key_entities": entities,
                    "ai_last_analyzed_at": fields.Datetime.now(),
                }
            )
            doc.message_post(
                body=Markup("<p><strong>%s</strong><br/>%s</p>")
                % (escape(self.env._("AI Document Summary")), escape(summary)),
                subtype_xmlid="mail.mt_note",
            )
        return True

    def action_ai_ask_question(self):
        gateway = self.env["complete.ai.gateway"]
        for doc in self:
            question = (doc.ai_question or "").strip()
            if not question:
                raise UserError(self.env._("Enter a question before querying AI."))
            body = doc._extract_ai_text()
            if not body:
                raise UserError(
                    self.env._("Document '%s' has no extractable text content.", doc.name)
                )
            prompt = (
                f"Document: {doc.name}\n\nContent:\n{body}\n\n"
                f"User Question:\n{question}"
            )
            result = gateway.olg_chat(
                prompt=prompt,
                system_prompt=(
                    "Answer the user's question strictly using the provided document text. "
                    "If the answer is not in the document, state that clearly. "
                    "Respond ONLY with JSON matching the schema."
                ),
                schema=DMS_QA_SCHEMA,
                res_model=doc._name,
                res_id=doc.id,
            )
            data = parse_json_payload(result.get("content") or "", "answer")
            answer = str(data.get("answer") or "").strip()
            citations = str(data.get("citations") or "").strip()
            full_answer = f"{answer}\n\n[{citations}]" if citations else answer
            doc.write(
                {
                    "ai_answer": full_answer,
                    "ai_last_analyzed_at": fields.Datetime.now(),
                }
            )
            doc.message_post(
                body=Markup("<p><strong>%s</strong> %s<br/><strong>%s</strong> %s</p>")
                % (
                    escape(self.env._("Q:")),
                    escape(question),
                    escape(self.env._("AI:")),
                    escape(full_answer),
                ),
                subtype_xmlid="mail.mt_note",
            )
        return True

    def action_ai_open_assistant(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Document AI Assistant"),
            "res_model": "complete.ai.assistant.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_res_model": self._name,
                "default_res_id": self.id,
                "default_post_as": "note",
            },
        }
