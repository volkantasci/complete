# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""AI sales follow-up and upsell copilot for sale.order."""

from __future__ import annotations

from typing import Any

from markupsafe import Markup, escape
from odoo import fields, models

from .crm_lead_ai import decode_ai_json

SALES_COPILOT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "followup_draft": {"type": "string"},
        "upsell_ideas": {"type": "string"},
    },
    "required": ["followup_draft", "upsell_ideas"],
}


class SaleOrderGrowthAi(models.Model):
    _inherit = "sale.order"

    ai_followup_draft = fields.Text(string="AI Follow-Up Draft", copy=False)
    ai_upsell_ideas = fields.Text(string="AI Upsell Suggestions", copy=False)
    ai_last_assisted_at = fields.Datetime(string="Last AI Assist", readonly=True, copy=False)

    def action_ai_sales_copilot(self):
        gateway = self.env["complete.ai.gateway"]
        for order in self:
            line_text = "\n".join(
                f"- {ln.name} x{ln.product_uom_qty} = {ln.price_subtotal}"
                for ln in order.order_line
                if not ln.display_type
            )
            prompt = (
                f"Sales Order: {order.name} ({order.state})\n"
                f"Customer: {order.partner_id.name} | Total: {order.amount_total} "
                f"{order.currency_id.name}\n\n"
                f"Lines:\n{line_text or '(no lines)'}"
            )
            result = gateway.olg_chat(
                prompt=prompt,
                system_prompt=(
                    "You are an enterprise sales copilot. Draft a concise customer follow-up "
                    "email and suggest relevant upsell/cross-sell items based on the order lines. "
                    "Respond ONLY with JSON matching the schema."
                ),
                schema=SALES_COPILOT_SCHEMA,
                res_model=order._name,
                res_id=order.id,
            )
            data = decode_ai_json(result.get("content") or "", "followup_draft")
            draft = str(data.get("followup_draft") or "").strip()
            upsell = str(data.get("upsell_ideas") or "").strip()
            order.write(
                {
                    "ai_followup_draft": draft,
                    "ai_upsell_ideas": upsell,
                    "ai_last_assisted_at": fields.Datetime.now(),
                }
            )
            order.message_post(
                body=Markup("<p><strong>%s</strong><br/>%s</p>")
                % (escape(self.env._("AI Sales Follow-Up Draft")), escape(draft)),
                subtype_xmlid="mail.mt_note",
            )
        return True
