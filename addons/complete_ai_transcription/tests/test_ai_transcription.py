# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Tests for complete_ai_transcription: wizard, gateway contract, permissions, errors."""

from __future__ import annotations

import base64
from unittest.mock import MagicMock, patch

from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged


def _mock_response(payload, status_code=200):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = payload
    resp.text = "{}"
    return resp


AUDIO_B64 = base64.b64encode(b"ID3fake-audio-bytes").decode("ascii")
TRANSCRIPT_RESULT = {
    "jsonrpc": "2.0",
    "id": "1",
    "result": {"text": "Müşteri görüşmesi: teklif onaylandı."},
}


@tagged("post_install", "-at_install")
class TestCompleteAiTranscription(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        params = cls.env["ir.config_parameter"].sudo()
        params.set_str("complete_ai_gateway.endpoint", "http://ai-gateway.local:8000")
        params.set_int("complete_ai_gateway.timeout", 30)

    def _wizard(self, partner, **extra):
        vals = {
            "audio": AUDIO_B64,
            "audio_filename": "meeting.mp3",
            "res_model": "res.partner",
            "res_id": partner.id,
            "insert_target": "chatter",
        }
        vals.update(extra)
        return self.env["complete.ai.transcription.wizard"].create(vals)

    def test_01_wizard_calls_gateway_contract_and_inserts_chatter(self):
        partner = self.env["res.partner"].create({"name": "Transcription Customer"})
        wizard = self._wizard(partner, language="tr")
        with patch(
            "odoo.addons.complete_ai_gateway.models.ai_gateway.requests.post",
            return_value=_mock_response(TRANSCRIPT_RESULT),
        ) as mock_post:
            wizard.action_transcribe()
        self.assertEqual(mock_post.call_count, 1)
        self.assertEqual(
            mock_post.call_args.args[0],
            "http://ai-gateway.local:8000/api/odoo_ai/1/get_transcription",
        )
        sent = mock_post.call_args.kwargs["json"]["params"]
        self.assertEqual(sent["audio"], AUDIO_B64)
        self.assertEqual(sent["mimetype"], "audio/mpeg")
        self.assertEqual(sent["language"], "tr")
        self.assertEqual(wizard.transcript, "Müşteri görüşmesi: teklif onaylandı.")
        self.assertEqual(wizard.state, "done")
        self.assertTrue(wizard.job_id)
        self.assertEqual(wizard.job_id.state, "done")

        before = len(partner.message_ids)
        wizard.action_insert()
        self.assertEqual(len(partner.message_ids), before + 1)
        self.assertIn("tekli", partner.message_ids[0].body)
        self.assertIn("Müşteri görüşmesi", partner.message_ids[0].body)
        log = self.env["complete.ai.log"].search([("operation", "=", "transcribe")], limit=1)
        self.assertTrue(log)
        self.assertEqual(log.endpoint_path, "/api/odoo_ai/1/get_transcription")

    def test_02_insert_into_text_field(self):
        partner = self.env["res.partner"].create({"name": "Field Target", "comment": "Existing"})
        wizard = self._wizard(partner, insert_target="field", target_field_name="comment")
        with patch(
            "odoo.addons.complete_ai_gateway.models.ai_gateway.requests.post",
            return_value=_mock_response(TRANSCRIPT_RESULT),
        ):
            wizard.action_transcribe()
            wizard.action_insert()
        self.assertIn("Existing", partner.comment)
        self.assertIn("Müşteri görüşmesi", partner.comment)

    def test_03_gateway_error_is_recorded_on_job(self):
        partner = self.env["res.partner"].create({"name": "Error Customer"})
        wizard = self._wizard(partner)
        err_resp = {
            "jsonrpc": "2.0",
            "id": "1",
            "error": {
                "code": -32000,
                "message": "ProviderError",
                "data": {"name": "ProviderError", "message": "Transkripsiyon etkin değil."},
            },
        }
        caught = None
        with patch(
            "odoo.addons.complete_ai_gateway.models.ai_gateway.requests.post",
            return_value=_mock_response(err_resp),
        ):
            try:
                wizard.action_transcribe()
            except UserError as exc:
                caught = exc
        # A plain try/except keeps the job/error writes; assertRaises would roll
        # them back together with its implicit savepoint in Odoo 20.
        self.assertIsNotNone(caught)
        self.assertIn("Transkripsiyon etkin değil", str(caught))
        job = wizard.job_id
        self.assertTrue(job)
        self.assertEqual(job.state, "error")
        self.assertIn("Transkripsiyon etkin değil", job.error_message)
        self.assertFalse(wizard.transcript)
        self.assertIn("Transkripsiyon etkin değil", wizard.error_message)
        self.assertEqual(wizard.state, "new")

    def test_04_empty_transcript_and_unsupported_type(self):
        partner = self.env["res.partner"].create({"name": "Empty Customer"})
        wizard = self._wizard(partner, audio_filename="notes.txt")
        with self.assertRaises(UserError):
            wizard.action_transcribe()
        # OGG/WebM are valid audio types
        wizard2 = self._wizard(partner, audio_filename="recording.webm")
        with patch(
            "odoo.addons.complete_ai_gateway.models.ai_gateway.requests.post",
            return_value=_mock_response({"jsonrpc": "2.0", "id": "1", "result": {"text": ""}}),
        ) as mock_post:
            with self.assertRaises(UserError):
                wizard2.action_transcribe()
            self.assertEqual(mock_post.call_args.kwargs["json"]["params"]["mimetype"], "audio/webm")

    def test_05_job_security_and_record_access(self):
        partner = self.env["res.partner"].create({"name": "Owned Partner"})
        job = self.env["complete.ai.transcription"]._create_job_from_audio(
            "meeting.mp3",
            b"ID3fake",
            "audio/mpeg",
            target_model="res.partner",
            target_res_id=partner.id,
        )
        self.assertEqual(job.state, "draft")
        self.assertEqual(job.audio_size, 7)
        self.assertEqual(job.attachment_id.res_model, "complete.ai.transcription")
        internal = self.env["res.users"].create(
            {
                "name": "Internal TX",
                "login": "tx_internal_user",
                "group_ids": [(6, 0, [self.env.ref("base.group_user").id])],
            }
        )
        # Internal users can read the job but cannot access another company
        job_internal = job.with_user(internal)
        job_internal.read(["name", "transcript"])
        other_company = self.env["res.company"].create({"name": "Other TX Co"})
        job_other = self.env["complete.ai.transcription"].with_company(other_company).create(
            {"name": "Other Co Job", "company_id": other_company.id}
        )
        with self.assertRaises(AccessError):
            job_other.with_user(internal).read(["name"])

    def test_06_mail_thread_action_and_wizard_target(self):
        partner = self.env["res.partner"].create({"name": "Chatter Partner"})
        action = partner.action_open_ai_transcription()
        self.assertEqual(action["res_model"], "complete.ai.transcription.wizard")
        ctx = action["context"]
        self.assertEqual(ctx["default_res_model"], "res.partner")
        self.assertEqual(ctx["default_res_id"], partner.id)
        self.assertEqual(ctx["default_insert_target"], "chatter")

    def test_07_oversized_audio_rejected_before_network(self):
        self.env["res.partner"].create({"name": "Big Audio"})
        with patch(
            "odoo.addons.complete_ai_gateway.models.ai_gateway.requests.post",
        ) as mock_post:
            with self.assertRaises(UserError):
                self.env["complete.ai.transcription"]._create_job_from_audio(
                    "huge.wav", b"x" * (20 * 1024 * 1024 + 1), "audio/wav"
                )
        self.assertEqual(mock_post.call_count, 0)
