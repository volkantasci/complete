# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Tests for complete_ai_gateway client, HMAC webhooks, prompts, and assistant wizard."""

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
class TestCompleteAiGateway(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        params = cls.env["ir.config_parameter"].sudo()
        params.set_str("complete_ai_gateway.endpoint", "http://ai-gateway.local:8000")
        params.set_int("complete_ai_gateway.timeout", 30)
        params.set_str("complete_ai_gateway.webhook_secret", "test-secret-key")
        params.set_str("complete_ai_gateway.webhook_base_url", "http://odoo.local:8069")

    def test_01_endpoint_validation(self):
        params = self.env["ir.config_parameter"].sudo()
        params.set_str("complete_ai_gateway.endpoint", "")
        with self.assertRaises(UserError):
            self.env["complete.ai.gateway"]._get_endpoint()

        params.set_str("complete_ai_gateway.endpoint", "ftp://invalid.local")
        with self.assertRaises(UserError):
            self.env["complete.ai.gateway"]._get_endpoint()

    def test_02_health_check_and_settings_button(self):
        health = {
            "status": "ok",
            "provider": "deepseek",
            "model": "deepseek-chat",
            "ocr_enabled": True,
            "embeddings_enabled": True,
        }
        caps = {
            "service": "odoo-ai-gateway",
            "olg_enabled": True,
            "ocr_doc_types": ["invoice", "expense", "applicant"],
        }
        with patch(
            "odoo.addons.complete_ai_gateway.models.ai_gateway.requests.get",
            side_effect=[_mock_response(health), _mock_response(caps)],
        ) as mock_get:
            settings = self.env["res.config.settings"].create(
                {"complete_ai_endpoint": "http://ai-gateway.local:8000"}
            )
            action = settings.action_complete_ai_test_connection()

        self.assertEqual(mock_get.call_count, 2)
        self.assertEqual(action["tag"], "display_notification")
        self.assertEqual(action["params"]["type"], "success")
        self.assertIn("deepseek", action["params"]["message"])
        self.assertIn("applicant", action["params"]["message"])

        logs = self.env["complete.ai.log"].search([("operation", "=", "health")])
        self.assertGreaterEqual(len(logs), 2)
        self.assertTrue(all(log.status == "success" for log in logs[:2]))

    def test_03_complete_sync_olg_embed_and_ocr_client(self):
        sync_resp = {
            "jsonrpc": "2.0",
            "id": "1",
            "result": {
                "result": {
                    "role": "assistant",
                    "content": [{"type": "text", "text": "Merhaba!"}],
                }
            },
        }
        olg_resp = {
            "jsonrpc": "2.0",
            "id": "2",
            "result": {"status": "success", "content": "Özet hazır.", "assistant": {}},
        }
        embed_resp = {
            "jsonrpc": "2.0",
            "id": "3",
            "result": {"data": [{"embedding": [0.1, 0.2, 0.3]}]},
        }
        ocr_parse_resp = {
            "jsonrpc": "2.0",
            "id": "4",
            "result": {"status": "success", "document_token": "tok123"},
        }
        ocr_get_resp = {
            "jsonrpc": "2.0",
            "id": "5",
            "result": {
                "status": "success",
                "results": [{"total": {"selected_value": {"content": 120.0}}}],
            },
        }
        ocr_val_resp = {
            "jsonrpc": "2.0",
            "id": "6",
            "result": {"status": "success"},
        }

        gw = self.env["complete.ai.gateway"]
        with patch(
            "odoo.addons.complete_ai_gateway.models.ai_gateway.requests.post",
            side_effect=[
                _mock_response(sync_resp),
                _mock_response(olg_resp),
                _mock_response(embed_resp),
                _mock_response(ocr_parse_resp),
                _mock_response(ocr_get_resp),
                _mock_response(ocr_val_resp),
            ],
        ) as mock_post:
            res_sync = gw.complete_sync([{"role": "user", "content": "Selam"}])
            res_olg = gw.olg_chat("Bu kaydı özetle")
            res_embed = gw.embed(["fatura", "makbuz"])
            res_parse = gw.ocr_parse(
                "expense", ["JVBERi0xLjQK"], webhook_url="http://odoo.local/complete_ocr/request_done"
            )
            res_get = gw.ocr_get_result("expense", "tok123")
            res_val = gw.ocr_validate("expense", "tok123")

        self.assertEqual(mock_post.call_count, 6)
        self.assertEqual(res_sync["text"], "Merhaba!")
        self.assertEqual(res_olg["content"], "Özet hazır.")
        self.assertEqual(res_embed["data"][0]["embedding"], [0.1, 0.2, 0.3])
        self.assertEqual(res_parse["document_token"], "tok123")
        self.assertEqual(res_get["status"], "success")
        self.assertEqual(res_val["status"], "success")

        # Verify unsupported OCR doc type raises cleanly without network call
        with self.assertRaises(UserError):
            gw.ocr_parse("unknown_type", ["abc"])

    def test_04_jsonrpc_error_propagates_and_logs(self):
        err_resp = {
            "jsonrpc": "2.0",
            "id": "1",
            "error": {
                "code": 200,
                "message": "Server Error",
                "data": {"name": "ProviderError", "message": "API key eksik."},
            },
        }
        caught = None
        with patch(
            "odoo.addons.complete_ai_gateway.models.ai_gateway.requests.post",
            return_value=_mock_response(err_resp),
        ):
            try:
                self.env["complete.ai.gateway"].olg_chat("Test")
            except UserError as exc:
                caught = exc
        self.assertIsNotNone(caught)
        self.assertIn("API key eksik.", str(caught))
        log = self.env["complete.ai.log"].search([("status", "=", "error")], limit=1)
        self.assertTrue(log)
        self.assertIn("API key eksik.", log.error_message)

        with patch(
            "odoo.addons.complete_ai_gateway.models.ai_gateway.requests.get",
            return_value=_mock_response({"detail": "unavailable"}, status_code=503),
        ):
            settings = self.env["res.config.settings"].create({})
            action = settings.action_complete_ai_test_connection()
        self.assertEqual(action["params"]["type"], "danger")

    def test_05_async_completion_and_hmac_webhook(self):
        gw = self.env["complete.ai.gateway"]
        with patch(
            "odoo.addons.complete_ai_gateway.models.ai_gateway.requests.post",
            return_value=_mock_response({"jsonrpc": "2.0", "id": "1", "result": {}}),
        ) as mock_post:
            req = gw.complete_async(
                [{"role": "user", "content": "Async hello"}],
                instructions=["Be brief"],
            )
        self.assertEqual(req.state, "pending")
        sent_params = mock_post.call_args.kwargs["json"]["params"]
        self.assertEqual(
            sent_params["webhook_url"],
            "http://odoo.local:8069/complete_ai/completion_result_ready",
        )
        self.assertEqual(sent_params["webhook_secret"], "test-secret-key")

        llm_result = {
            "role": "assistant",
            "content": [{"type": "text", "text": "Async answer ready."}],
        }
        # Reject tampered signature
        code, body = self.env["complete.ai.request"]._handle_webhook_payload(
            {
                "request_uuid": req.request_uuid,
                "llm_result": llm_result,
                "llm_error": None,
                "signature": "bad-signature",
            }
        )
        self.assertEqual(code, 403)
        self.assertEqual(body["status"], "invalid_signature")
        self.assertEqual(req.state, "pending")

        # Accept valid HMAC-SHA256 signature matching odoo-ai-gateway protocol
        valid_sig = gw._compute_webhook_signature(req.request_uuid, llm_result, None)
        code, body = self.env["complete.ai.request"]._handle_webhook_payload(
            {
                "request_uuid": req.request_uuid,
                "llm_result": llm_result,
                "llm_error": None,
                "signature": valid_sig,
            }
        )
        self.assertEqual(code, 200)
        self.assertEqual(body["state"], "done")
        self.assertEqual(req.state, "done")
        self.assertEqual(req.result_text, "Async answer ready.")
        self.assertTrue(req.completed_at)

        # Disallow unsafe callback method names
        with self.assertRaises(UserError):
            gw.complete_async(
                [{"role": "user", "content": "x"}],
                callback_model="res.partner",
                callback_method="unlink",
                callback_res_id=1,
            )

    def test_06_ai_assistant_wizard_and_chatter_post(self):
        partner = self.env["res.partner"].create({"name": "Anadolu Teknoloji A.Ş."})
        partner.message_post(body="Müşteri KDV iade faturasını sordu.")

        prompt = self.env.ref("complete_ai_gateway.prompt_summarize_thread")
        wizard = self.env["complete.ai.assistant.wizard"].create(
            {
                "res_model": "res.partner",
                "res_id": partner.id,
                "prompt_id": prompt.id,
                "system_prompt": prompt.system_prompt,
                "user_prompt": "Kısa bir özet çıkar.",
                "post_as": "note",
            }
        )
        olg_resp = {
            "jsonrpc": "2.0",
            "id": "1",
            "result": {
                "status": "success",
                "content": "Müşteri KDV iade faturası hakkında bilgi talep etti.",
                "assistant": {},
            },
        }
        with patch(
            "odoo.addons.complete_ai_gateway.models.ai_gateway.requests.post",
            return_value=_mock_response(olg_resp),
        ) as mock_post:
            wizard.action_generate()

        sent_prompt = mock_post.call_args.kwargs["json"]["params"]["prompt"]
        self.assertIn("Anadolu Teknoloji A.Ş.", sent_prompt)
        self.assertIn("KDV iade", sent_prompt)
        self.assertEqual(
            wizard.response_text,
            "Müşteri KDV iade faturası hakkında bilgi talep etti.",
        )

        msg_count_before = len(partner.message_ids)
        wizard.action_post_to_chatter()
        self.assertEqual(len(partner.message_ids), msg_count_before + 1)
        self.assertIn("KDV iade faturası", partner.message_ids[0].body)

    def test_07_transcribe_calls_gateway_contract(self):
        transcript_resp = {
            "jsonrpc": "2.0",
            "id": "1",
            "result": {"text": "  Müşteri görüşmesi özeti.\n"},
        }
        gw = self.env["complete.ai.gateway"]
        with patch(
            "odoo.addons.complete_ai_gateway.models.ai_gateway.requests.post",
            return_value=_mock_response(transcript_resp),
        ) as mock_post:
            result = gw.transcribe(
                "data:audio/mpeg;base64,UklGRg==",
                mimetype="audio/mpeg",
                language="tr",
                res_model="res.partner",
                res_id=1,
            )
        self.assertEqual(mock_post.call_count, 1)
        url = mock_post.call_args.args[0]
        self.assertEqual(url, "http://ai-gateway.local:8000/api/odoo_ai/1/get_transcription")
        params = mock_post.call_args.kwargs["json"]["params"]
        self.assertEqual(params, {"audio": "UklGRg==", "mimetype": "audio/mpeg", "language": "tr"})
        self.assertEqual(result["text"], "Müşteri görüşmesi özeti.")
        self.assertEqual(result["raw"], {"text": "  Müşteri görüşmesi özeti.\n"})
        log = self.env["complete.ai.log"].search([("operation", "=", "transcribe")], limit=1)
        self.assertTrue(log)
        self.assertEqual(log.endpoint_path, "/api/odoo_ai/1/get_transcription")
        self.assertEqual(log.res_model, "res.partner")

        with self.assertRaises(UserError):
            gw.transcribe("   ")
