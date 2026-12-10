# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import json
from unittest.mock import patch

from odoo.tests import TransactionCase, tagged
from odoo.tools.binary import BinaryBytes


@tagged("post_install", "-at_install")
class TestCompleteProductivityAi(TransactionCase):
    def test_dms_file_ai_summary_and_qa(self):
        storage = self.env["dms.storage"].create(
            {"name": "AI Test Storage", "save_type": "database"}
        )
        directory = self.env["dms.directory"].create(
            {"name": "Contracts", "is_root_directory": True, "storage_id": storage.id}
        )
        doc_bytes = (
            b"Service Level Agreement between Acme Corp and Complete ERP.\n"
            b"Uptime guarantee: 99.95%. Payment terms: Net 30 days. Renewal: Annual."
        )
        dms_file = self.env["dms.file"].create(
            {
                "name": "sla_2026.txt",
                "directory_id": directory.id,
                "content": BinaryBytes(doc_bytes),
            }
        )

        mock_summary = {
            "content": json.dumps(
                {
                    "summary": "Annual SLA guaranteeing 99.95% uptime with Net 30 payment terms.",
                    "key_entities": "Acme Corp, Complete ERP, 99.95%, Net 30",
                }
            )
        }
        gw_cls = type(self.env["complete.ai.gateway"])
        with patch.object(gw_cls, "olg_chat", return_value=mock_summary):
            dms_file.action_ai_summarize()
        self.assertIn("99.95%", dms_file.ai_summary)
        self.assertIn("Acme Corp", dms_file.ai_key_entities)
        self.assertTrue(dms_file.ai_last_analyzed_at)

        dms_file.ai_question = "What are the payment terms?"
        mock_qa = {
            "content": json.dumps(
                {
                    "answer": "Payment terms are Net 30 days.",
                    "citations": "Line 2: Payment terms: Net 30 days.",
                }
            )
        }
        with patch.object(gw_cls, "olg_chat", return_value=mock_qa):
            dms_file.action_ai_ask_question()
        self.assertIn("Net 30", dms_file.ai_answer)

    def test_knowledge_article_and_sign_request_ai(self):
        page = self.env["document.page"].create(
            {
                "name": "Onboarding Checklist",
                "content": "<p>Step 1: Issue laptop. Step 2: Configure VPN and 2FA.</p>",
            }
        )
        mock_page = {
            "content": json.dumps(
                {
                    "summary": "Two-step IT onboarding checklist covering hardware and security.",
                    "key_takeaways": "- Issue laptop\n- Enable VPN and 2FA",
                }
            )
        }
        gw_cls = type(self.env["complete.ai.gateway"])
        with patch.object(gw_cls, "olg_chat", return_value=mock_page):
            page.action_ai_summarize_article()
        self.assertIn("onboarding", page.ai_summary.lower())
        self.assertIn("2FA", page.ai_key_takeaways)

        attachment = self.env["ir.attachment"].create(
            {
                "name": "supply.txt",
                "raw": (
                    b"Auto-renewal clause with 60-day notice. "
                    b"Liability capped at 12 months fees."
                ),
                "mimetype": "text/plain",
            }
        )
        template = self.env["sign.template"].create({"name": "Vendor Supply Template"})
        self.env["sign.document"].create(
            {"template_id": template.id, "attachment_id": attachment.id}
        )
        role = self.env["sign.item.role"].create({"name": "Vendor Signer"})
        sign_req = self.env["sign.request"].create(
            {
                "template_id": template.id,
                "reference": "Vendor Supply Contract",
                "subject": "Vendor Supply Contract",
                "request_item_ids": [
                    (0, 0, {"role_id": role.id, "partner_id": self.env.user.partner_id.id})
                ],
            }
        )
        mock_review = {
            "content": json.dumps(
                {
                    "summary": "Standard supply agreement with 12-month fee liability cap.",
                    "risk_highlights": "Auto-renewal requires 60-day cancellation notice.",
                }
            )
        }
        with patch.object(gw_cls, "olg_chat", return_value=mock_review):
            sign_req.action_ai_review_contract()
        self.assertIn("12-month", sign_req.ai_review_summary)
        self.assertIn("60-day", sign_req.ai_risk_highlights)
        self.assertEqual(
            sign_req.action_ai_open_assistant()["res_model"],
            "complete.ai.assistant.wizard",
        )
