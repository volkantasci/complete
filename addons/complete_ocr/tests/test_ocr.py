# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Tests for complete_ocr job tracking, webhook handling, and fallback cron."""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

from odoo.tests import TransactionCase, tagged


def _mock_response(payload: dict, status_code: int = 200) -> MagicMock:
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = payload
    resp.text = json.dumps(payload)
    return resp


@tagged("post_install", "-at_install")
class TestCompleteOcr(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        params = cls.env["ir.config_parameter"].sudo()
        params.set_str("complete_ai_gateway.endpoint", "http://ai-gateway.local:8000")
        params.set_str("complete_ai_gateway.webhook_base_url", "http://odoo.local:8069")

    def test_01_webhook_and_cron_poll_lifecycle(self):
        partner = self.env["res.partner"].create({"name": "OCR Target Partner"})
        job = self.env["complete.ocr.job"].create(
            {
                "name": "sample.pdf",
                "doc_type": "invoice",
                "res_model": "res.partner",
                "res_id": partner.id,
                "document_token": "tok-abc-123",
                "state": "processing",
            }
        )

        # First poll: still processing
        with patch(
            "odoo.addons.complete_ai_gateway.models.ai_gateway.requests.post",
            return_value=_mock_response(
                {"jsonrpc": "2.0", "id": "1", "result": {"status": "processing"}}
            ),
        ):
            completed = self.env["complete.ocr.job"]._cron_poll_processing_jobs()
        self.assertEqual(completed, 0)
        self.assertEqual(job.state, "processing")

        # Second poll via webhook callback: completed
        ocr_result = {
            "total": {"selected_value": {"content": 1200.0}},
            "full_text_annotation": "FATURA TOPLAM 1.200,00 TRY",
        }
        with patch(
            "odoo.addons.complete_ai_gateway.models.ai_gateway.requests.post",
            side_effect=[
                _mock_response(
                    {
                        "jsonrpc": "2.0",
                        "id": "2",
                        "result": {"status": "success", "results": [ocr_result]},
                    }
                ),
                _mock_response({"jsonrpc": "2.0", "id": "3", "result": {"status": "success"}}),
            ],
        ):
            code, body = self.env["complete.ocr.job"].handle_webhook_token("tok-abc-123")

        self.assertEqual(code, 200)
        self.assertEqual(body["status"], "done")
        self.assertEqual(job.state, "done")
        self.assertIn("1.200,00 TRY", job.full_text)
        self.assertTrue(job.completed_at)

        # Duplicate webhook call is idempotent
        code2, body2 = self.env["complete.ocr.job"].handle_webhook_token("tok-abc-123")
        self.assertEqual(code2, 200)
        self.assertEqual(body2["status"], "already_done")

        # Unknown token returns 404
        code3, body3 = self.env["complete.ocr.job"].handle_webhook_token("does-not-exist")
        self.assertEqual(code3, 404)
        self.assertEqual(body3["status"], "not_found")

    def test_02_gateway_error_marks_job_error(self):
        job = self.env["complete.ocr.job"].create(
            {
                "name": "corrupt.pdf",
                "doc_type": "expense",
                "res_model": "res.partner",
                "res_id": self.env.company.partner_id.id,
                "document_token": "tok-err-999",
                "state": "processing",
            }
        )
        with patch(
            "odoo.addons.complete_ai_gateway.models.ai_gateway.requests.post",
            return_value=_mock_response(
                {
                    "jsonrpc": "2.0",
                    "id": "1",
                    "result": {"status": "error_internal", "error": "Datalab timeout"},
                }
            ),
        ):
            job.action_poll_result()
        self.assertEqual(job.state, "error")
        self.assertIn("Datalab timeout", job.error_message)
