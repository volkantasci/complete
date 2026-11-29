# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Tests for complete_helpdesk_ai triage, routing suggestions, and draft reply posting."""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


def _mock_response(payload: dict, status_code: int = 200) -> MagicMock:
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = payload
    resp.text = json.dumps(payload)
    return resp


@tagged("post_install", "-at_install")
class TestCompleteHelpdeskAi(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        params = cls.env["ir.config_parameter"].sudo()
        params.set_str("complete_ai_gateway.endpoint", "http://ai-gateway.local:8000")
        cls.billing_cat = cls.env["helpdesk.ticket.category"].create({"name": "Faturalama"})
        cls.finance_team = cls.env["helpdesk.ticket.team"].create({"name": "Finans Destek"})
        cls.customer = cls.env["res.partner"].create({"name": "Ege Tekstil A.Ş."})

    def test_01_ai_triage_routes_and_posts_draft_reply(self):
        ticket = self.env["helpdesk.ticket"].create(
            {
                "name": "e-Fatura PDF indirilemiyor",
                "description": "<p>Kasım ayı faturamızın PDF dosyası açılmıyor, acil destek.</p>",
                "partner_id": self.customer.id,
            }
        )
        triage_json = json.dumps(
            {
                "summary": "Müşteri Kasım ayı e-Fatura PDF dosyasına erişemiyor.",
                "suggested_priority": "3",
                "suggested_category": "Faturalama",
                "suggested_team": "Finans Destek",
                "draft_reply": "Merhaba, faturanızı yeniden oluşturup portalınıza yükledik.",
            },
            ensure_ascii=False,
        )
        with patch(
            "odoo.addons.complete_ai_gateway.models.ai_gateway.requests.post",
            return_value=_mock_response(
                {
                    "jsonrpc": "2.0",
                    "id": "1",
                    "result": {"status": "success", "content": triage_json, "assistant": {}},
                }
            ),
        ):
            ticket.action_ai_triage()

        self.assertEqual(ticket.priority, "3")
        self.assertEqual(ticket.category_id, self.billing_cat)
        self.assertEqual(ticket.team_id, self.finance_team)
        self.assertIn("e-Fatura PDF", ticket.ai_summary)
        self.assertIn("portalınıza yükledik", ticket.ai_draft_reply)
        self.assertTrue(ticket.ai_last_triage_date)

        # Post reviewed draft reply to chatter and clear draft buffer
        msgs_before = len(ticket.message_ids)
        ticket.action_ai_post_draft_reply()
        self.assertEqual(len(ticket.message_ids), msgs_before + 1)
        self.assertIn("portalınıza yükledik", ticket.message_ids[0].body)
        self.assertFalse(ticket.ai_draft_reply)

        with self.assertRaises(UserError):
            ticket.action_ai_post_draft_reply()

    def test_02_open_ai_assistant_action(self):
        ticket = self.env["helpdesk.ticket"].create(
            {"name": "Giriş hatası", "description": "<p>Şifre sıfırlama bağlantısı gelmiyor.</p>"}
        )
        action = ticket.action_ai_open_assistant()
        self.assertEqual(action["res_model"], "complete.ai.assistant.wizard")
        self.assertEqual(action["context"]["default_res_model"], "helpdesk.ticket")
        self.assertEqual(action["context"]["default_res_id"], ticket.id)
