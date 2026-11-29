# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Interactive AI Assistant wizard for chatter records and general queries."""

from __future__ import annotations

from markupsafe import Markup, escape
from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import html2plaintext


class CompleteAiAssistantWizard(models.TransientModel):
    _name = "complete.ai.assistant.wizard"
    _description = "AI Assistant"

    res_model = fields.Char(string="Record Model", readonly=True)
    res_id = fields.Integer(string="Record ID", readonly=True)
    record_display_name = fields.Char(
        string="Record",
        compute="_compute_record_display_name",
    )
    prompt_id = fields.Many2one(
        "complete.ai.prompt",
        string="Prompt Template",
        domain="[('active', '=', True)]",
    )
    system_prompt = fields.Text(
        string="System Instruction",
        default="You are a concise, accurate ERP assistant. Answer in the user's language.",
    )
    user_prompt = fields.Text(string="Prompt", required=True)
    include_chatter = fields.Boolean(
        string="Include Recent Chatter Context",
        default=True,
        help="Include up to 10 recent messages from the linked record's chatter.",
    )
    response_text = fields.Text(string="AI Response")
    post_as = fields.Selection(
        selection=[
            ("note", "Internal Note"),
            ("comment", "Message / Reply"),
            ("preview", "Preview Only"),
        ],
        string="Post Mode",
        default="note",
        required=True,
    )

    @api.depends("res_model", "res_id")
    def _compute_record_display_name(self):
        for wizard in self:
            record = wizard._get_target_record()
            wizard.record_display_name = record.display_name if record else ""

    def _get_target_record(self):
        self.ensure_one()
        if not self.res_model or not self.res_id or self.res_model not in self.env:
            return None
        record = self.env[self.res_model].browse(self.res_id).exists()
        if record:
            record.check_access("read")
        return record

    def _collect_record_context(self) -> str:
        self.ensure_one()
        record = self._get_target_record()
        if not record:
            return ""
        lines = [f"Record: {record.display_name} ({record._name} #{record.id})"]
        for field_name in ("state", "partner_id", "amount_total", "date", "invoice_date", "ref"):
            if field_name in record._fields:
                value = record[field_name]
                if hasattr(value, "display_name") and value:
                    value = value.display_name
                if value not in (False, None, ""):
                    lines.append(f"{field_name}: {value}")
        if self.include_chatter and "message_ids" in record._fields:
            messages = record.message_ids.filtered(lambda m: m.body)[:10]
            if messages:
                lines.append("\nRecent messages:")
                for msg in reversed(messages):
                    author = msg.author_id.display_name or _("System")
                    body = html2plaintext(msg.body or "").strip()
                    if body:
                        lines.append(f"- [{msg.date}] {author}: {body[:600]}")
        return "\n".join(lines)

    @api.onchange("prompt_id")
    def _onchange_prompt_id(self):
        if not self.prompt_id:
            return
        self.system_prompt = self.prompt_id.system_prompt
        self.post_as = self.prompt_id.post_mode
        record = self._get_target_record()
        rendered = self.prompt_id.render_user_prompt(
            record_name=record.display_name if record else "",
            model_name=self.res_model or "",
            context_text="",
            user_input=self.user_prompt or "",
        )
        if rendered:
            self.user_prompt = rendered

    def action_generate(self):
        """Send the prompt and optional record context to the AI gateway."""
        self.ensure_one()
        if not (self.user_prompt or "").strip():
            raise UserError(_("Please enter a prompt before generating a response."))
        context_text = self._collect_record_context()
        if self.prompt_id:
            final_prompt = self.prompt_id.render_user_prompt(
                record_name=self.record_display_name or "",
                model_name=self.res_model or "",
                context_text=context_text,
                user_input=self.user_prompt.strip(),
            )
        elif context_text:
            final_prompt = f"{context_text}\n\nUser request:\n{self.user_prompt.strip()}"
        else:
            final_prompt = self.user_prompt.strip()

        result = self.env["complete.ai.gateway"].olg_chat(
            prompt=final_prompt,
            system_prompt=self.system_prompt or None,
            res_model=self.res_model or None,
            res_id=self.res_id or None,
        )
        self.response_text = result.get("content") or ""
        return {
            "type": "ir.actions.act_window",
            "name": _("AI Assistant"),
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    def action_post_to_chatter(self):
        """Post the generated AI response to the target record's chatter."""
        self.ensure_one()
        if not (self.response_text or "").strip():
            raise UserError(_("Generate a response before posting to chatter."))
        record = self._get_target_record()
        if not record or not hasattr(record, "message_post"):
            raise UserError(_("This AI session is not linked to a chatter-enabled record."))
        if self.post_as == "preview":
            return {"type": "ir.actions.act_window_close"}

        subtype = "mail.mt_comment" if self.post_as == "comment" else "mail.mt_note"
        escaped_lines = Markup("<br/>").join(
            escape(line) for line in self.response_text.splitlines()
        )
        body = Markup("<p><strong>%s</strong></p><p>%s</p>") % (
            escape(_("AI Assistant")),
            escaped_lines,
        )
        record.message_post(body=body, subtype_xmlid=subtype)
        return {"type": "ir.actions.act_window_close"}
