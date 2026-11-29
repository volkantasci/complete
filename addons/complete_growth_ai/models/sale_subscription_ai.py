# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""AI churn risk & renewal strategy advisor for OCA sale.subscription."""

from __future__ import annotations

from typing import Any

from markupsafe import Markup, escape
from odoo import fields, models

from .crm_lead_ai import decode_ai_json

RENEWAL_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "churn_risk": {"type": "string"},
        "renewal_brief": {"type": "string"},
    },
    "required": ["churn_risk", "renewal_brief"],
}


class SaleSubscriptionGrowthAi(models.Model):
    _inherit = "sale.subscription"

    ai_churn_risk = fields.Char(string="AI Churn Risk Level", copy=False)
    ai_renewal_brief = fields.Text(string="AI Renewal Strategy", copy=False)
    ai_last_briefed_at = fields.Datetime(string="Last AI Renewal Brief", readonly=True, copy=False)

    def action_ai_renewal_brief(self):
        gateway = self.env["complete.ai.gateway"]
        for sub in self:
            items = "\n".join(
                f"- {ln.name}: qty={ln.product_uom_qty}, price={ln.price_unit}"
                for ln in sub.sale_subscription_line_ids
            )
            prompt = (
                f"Subscription: {sub.name} | Customer: {sub.partner_id.name}\n"
                f"Stage: {sub.stage_id.name or '-'} | Recurring Total: {sub.recurring_total}\n"
                f"Start: {sub.date_start or '-'} | "
                f"Next Invoice: {sub.recurring_next_date or '-'}\n\n"
                f"Recurring Lines:\n{items or '(none)'}"
            )
            result = gateway.olg_chat(
                prompt=prompt,
                system_prompt=(
                    "You are a customer success and subscription renewal strategist. "
                    "Assess churn risk (Low / Medium / High) and provide a concrete renewal "
                    "and expansion playbook. Respond ONLY with JSON matching the schema."
                ),
                schema=RENEWAL_SCHEMA,
                res_model=sub._name,
                res_id=sub.id,
            )
            data = decode_ai_json(result.get("content") or "", "renewal_brief")
            risk = str(data.get("churn_risk") or "Medium").strip()[:64]
            brief = str(data.get("renewal_brief") or "").strip()
            sub.write(
                {
                    "ai_churn_risk": risk,
                    "ai_renewal_brief": brief,
                    "ai_last_briefed_at": fields.Datetime.now(),
                }
            )
            sub.message_post(
                body=Markup("<p><strong>%s (%s)</strong><br/>%s</p>")
                % (escape(self.env._("AI Renewal Brief")), escape(risk), escape(brief)),
                subtype_xmlid="mail.mt_note",
            )
        return True
