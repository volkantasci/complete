# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Reusable prompt templates for Complete AI Gateway."""

from __future__ import annotations

from odoo import fields, models


class CompleteAiPrompt(models.Model):
    _name = "complete.ai.prompt"
    _description = "AI Prompt Template"
    _order = "sequence, name, id"

    name = fields.Char(required=True, translate=True)
    code = fields.Char(index=True, help="Optional machine identifier for programmatic lookup.")
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        help="Leave empty to share this prompt across all companies.",
    )
    model_id = fields.Many2one(
        "ir.model",
        string="Applies to Model",
        ondelete="cascade",
        help="Optional model filter when opening the AI Assistant on a record.",
    )
    system_prompt = fields.Text(
        required=True,
        translate=True,
        help="System instruction sent to the AI gateway.",
    )
    user_template = fields.Text(
        required=True,
        translate=True,
        default="{context}\n\n{user_input}",
        help=(
            "Prompt template supporting placeholders: {record_name}, {model_name}, "
            "{context}, and {user_input}."
        ),
    )
    post_mode = fields.Selection(
        selection=[
            ("note", "Internal Note"),
            ("comment", "Message / Reply"),
            ("preview", "Preview Only"),
        ],
        default="note",
        required=True,
    )

    def render_user_prompt(
        self,
        *,
        record_name: str = "",
        model_name: str = "",
        context_text: str = "",
        user_input: str = "",
    ) -> str:
        """Render the user template without raising on missing or extra braces."""
        self.ensure_one()
        template = self.user_template or "{context}\n\n{user_input}"
        replacements = {
            "{record_name}": record_name or "",
            "{model_name}": model_name or "",
            "{context}": context_text or "",
            "{user_input}": user_input or "",
        }
        rendered = template
        for token, value in replacements.items():
            rendered = rendered.replace(token, value)
        return rendered.strip()
