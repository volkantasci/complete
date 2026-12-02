# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import json
from unittest.mock import patch

from odoo import Command
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestCompleteGrowthAi(TransactionCase):
    def test_lead_sale_and_subscription_ai_bridges(self):
        partner = self.env["res.partner"].create({"name": "Enterprise Prospect"})
        product = self.env["product.product"].create(
            {"name": "Annual ERP Plan", "list_price": 12000.0, "type": "service"}
        )
        gw_cls = type(self.env["complete.ai.gateway"])

        # 1. CRM Lead qualification
        lead = self.env["crm.lead"].create(
            {
                "name": "ERP Migration 250 Users",
                "partner_id": partner.id,
                "expected_revenue": 120000.0,
            }
        )
        lead_resp = {
            "content": json.dumps(
                {
                    "score": 88,
                    "rationale": "Strong budget fit and clear migration scope.",
                    "next_action": "Book technical architecture workshop with CFO & CTO.",
                }
            )
        }
        with patch.object(gw_cls, "olg_chat", return_value=lead_resp):
            lead.action_ai_qualify_lead()
        self.assertAlmostEqual(lead.ai_fit_score, 88.0, places=1)
        self.assertIn("workshop", lead.ai_next_action)

        # 2. Sales Order copilot
        order = self.env["sale.order"].create(
            {
                "partner_id": partner.id,
                "order_line": [Command.create({"product_id": product.id, "product_uom_qty": 2.0})],
            }
        )
        sale_resp = {
            "content": json.dumps(
                {
                    "followup_draft": "Thank you for reviewing our Annual ERP Plan proposal.",
                    "upsell_ideas": "Offer onboarding package and 24/7 SLA support.",
                }
            )
        }
        with patch.object(gw_cls, "olg_chat", return_value=sale_resp):
            order.action_ai_sales_copilot()
        self.assertIn("Annual ERP Plan", order.ai_followup_draft)
        self.assertIn("SLA", order.ai_upsell_ideas)

        # 3. Subscription renewal advisor (on standalone sale_subscription)
        plan = self.env["sale.subscription.plan"].create(
            {
                "name": "Annual Recurring",
                "billing_period_value": 1,
                "billing_period_unit": "year",
            }
        )
        sub_product = self.env["product.product"].create(
            {
                "name": "Annual ERP Subscription",
                "list_price": 12000.0,
                "type": "service",
                "recurring_invoice": True,
            }
        )
        sub = self.env["sale.order"].create(
            {
                "partner_id": partner.id,
                "plan_id": plan.id,
                "is_subscription": True,
                "order_line": [
                    Command.create(
                        {
                            "product_id": sub_product.id,
                            "product_uom_qty": 1.0,
                            "recurring_invoice": True,
                        }
                    )
                ],
            }
        )
        sub_resp = {
            "content": json.dumps(
                {
                    "churn_risk": "Low",
                    "renewal_brief": "High adoption; propose multi-year lock-in discount.",
                }
            )
        }
        with patch.object(gw_cls, "olg_chat", return_value=sub_resp):
            sub.action_ai_renewal_brief()
        self.assertEqual(sub.ai_churn_risk, "Low")
        self.assertIn("multi-year", sub.ai_renewal_brief)
