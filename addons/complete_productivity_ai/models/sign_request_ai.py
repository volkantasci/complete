# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""AI pre-signature contract review bridge for sign.request."""

from __future__ import annotations

from typing import Any

from markupsafe import Markup, escape
from odoo import fields, models
from odoo.exceptions import UserError

from .text_extractor import extract_document_text, parse_json_payload

CONTRACT_REVIEW_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "summary": {"type": "string"},
        "risk_highlights": {"type": "string"},
    },
    "required": ["summary", "risk_highlights"],
}


class SignRequestAi(models.Model):
    _inherit = "sign.request"

    ai_review_summary = fields.Text(string="AI Contract Overview", copy=False)
    ai_risk_highlights = fields.Text(string="Key Clauses & Risks (AI)", copy=False)
    ai_last_reviewed_at = fields.Datetime(string="Last AI Review", readonly=True, copy=False)

    def _collect_review_text(self) -> str:
        self.ensure_one()
        chunks: list[str] = []
        seen_att_ids: set[int] = set()
        for rdoc in self.request_document_ids:
            att = rdoc.document_id.attachment_id.sudo()
            payload = rdoc.file or (att.raw if att else b"")
            if att:
                seen_att_ids.add(att.id)
            extracted = extract_document_text(
                payload,
                filename=(att.name if att else "") or "",
                mimetype=(att.mimetype if att else "") or "",
            )
            if extracted:
                chunks.append(extracted)
        for doc in self.template_document_ids:
            att = doc.attachment_id.sudo()
            if not att or att.id in seen_att_ids:
                continue
            seen_att_ids.add(att.id)
            extracted = extract_document_text(
                att.raw,
                filename=att.name or "",
                mimetype=att.mimetype or "",
            )
            if extracted:
                chunks.append(extracted)
        return "\n\n".join(chunks)[:12000]

    def action_ai_review_contract(self):
        gateway = self.env["complete.ai.gateway"]
        for req in self:
            doc_text = req._collect_review_text()
            if not doc_text:
                raise UserError(
                    self.env._("Attach a readable document before running AI contract review.")
                )
            signers = ", ".join(
                item.partner_id.name or item.signer_email or "Signer"
                for item in req.request_item_ids
            )
            prompt = (
                f"Signature Request: {req.subject or req.reference} ({req.reference})\n"
                f"Status: {req.state} | Signers: {signers or '-'}\n\n"
                f"Document Text:\n{doc_text}"
            )
            result = gateway.olg_chat(
                prompt=prompt,
                system_prompt=(
                    "You are a contract review assistant. Summarize the attached agreement "
                    "and highlight obligations, renewal terms, liability caps, or missing items "
                    "to verify before signing. Respond ONLY with JSON matching the schema."
                ),
                schema=CONTRACT_REVIEW_SCHEMA,
                res_model=req._name,
                res_id=req.id,
            )
            data = parse_json_payload(result.get("content") or "", "summary")
            summary = str(data.get("summary") or "").strip()
            risks = str(data.get("risk_highlights") or "").strip()
            req.write(
                {
                    "ai_review_summary": summary,
                    "ai_risk_highlights": risks,
                    "ai_last_reviewed_at": fields.Datetime.now(),
                }
            )
            req.message_post(
                body=Markup("<p><strong>%s</strong><br/>%s</p>")
                % (escape(self.env._("AI Pre-Signature Review")), escape(summary)),
                subtype_xmlid="mail.mt_note",
            )
        return True

    def action_ai_open_assistant(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Contract AI Assistant"),
            "res_model": "complete.ai.assistant.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_res_model": self._name,
                "default_res_id": self.id,
                "default_post_as": "note",
            },
        }
