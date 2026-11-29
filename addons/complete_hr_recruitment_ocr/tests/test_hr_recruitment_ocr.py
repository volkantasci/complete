# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Tests for complete_hr_recruitment_ocr CV/resume parsing."""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

from odoo.tests import TransactionCase, tagged
from odoo.tools.binary import BinaryBytes


def _mock_response(payload: dict, status_code: int = 200) -> MagicMock:
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = payload
    resp.text = json.dumps(payload)
    return resp


@tagged("post_install", "-at_install")
class TestCompleteHrRecruitmentOcr(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        params = cls.env["ir.config_parameter"].sudo()
        params.set_str("complete_ai_gateway.endpoint", "http://ai-gateway.local:8000")
        params.set_str("complete_ai_gateway.webhook_base_url", "http://odoo.local:8069")
        cls.python_tag = cls.env["hr.applicant.category"].create({"name": "Python"})

    def test_01_applicant_cv_ocr_populates_contact_tags_and_notes(self):
        applicant = self.env["hr.applicant"].create({"partner_name": ""})
        self.env["ir.attachment"].create(
            {
                "name": "deniz_kaya_cv.pdf",
                "res_model": "hr.applicant",
                "res_id": applicant.id,
                "mimetype": "application/pdf",
                "raw": BinaryBytes(b"%PDF-1.4\nDeniz Kaya CV", filename="deniz_kaya_cv.pdf"),
            }
        )

        with patch(
            "odoo.addons.complete_ai_gateway.models.ai_gateway.requests.post",
            return_value=_mock_response(
                {
                    "jsonrpc": "2.0",
                    "id": "1",
                    "result": {"status": "success", "document_token": "cv-tok-001"},
                }
            ),
        ) as mock_post:
            applicant.action_ocr_digitize()

        self.assertIn("/api/extract/applicant/2/parse", mock_post.call_args.args[0])
        self.assertEqual(applicant.ocr_state, "processing")

        cv_result = {
            "name": {"selected_value": {"content": "Deniz Kaya"}},
            "email": {"selected_value": {"content": "deniz.kaya@example.com"}},
            "phone": {"selected_value": {"content": "+90 532 555 0101"}},
            "mobile": {"selected_value": {"content": ""}},
            "linkedin": {"selected_value": {"content": "https://linkedin.com/in/denizkaya"}},
            "location": {"selected_value": {"content": "İstanbul"}},
            "summary": {"selected_value": {"content": "Kıdemli Python ve ERP geliştiricisi."}},
            "experience_years": {"selected_value": {"content": 8.0}},
            "skills": ["Python", "PostgreSQL", "FastAPI"],
            "languages": ["Türkçe", "İngilizce"],
            "education": [
                {
                    "school": "İTÜ",
                    "degree": "Lisans",
                    "field": "Bilgisayar Mühendisliği",
                    "year": "2018",
                }
            ],
            "work_experience": [
                {
                    "company": "Anadolu Yazılım",
                    "role": "Lead Developer",
                    "period": "2021-2026",
                    "highlights": "ERP modülleri geliştirdi.",
                }
            ],
            "full_text_annotation": "DENİZ KAYA ÖZGEÇMİŞ",
            "extraction": {},
        }
        with patch(
            "odoo.addons.complete_ai_gateway.models.ai_gateway.requests.post",
            side_effect=[
                _mock_response(
                    {
                        "jsonrpc": "2.0",
                        "id": "2",
                        "result": {"status": "success", "results": [cv_result]},
                    }
                ),
                _mock_response({"jsonrpc": "2.0", "id": "3", "result": {"status": "success"}}),
            ],
        ):
            code, body = self.env["complete.ocr.job"].handle_webhook_token("cv-tok-001")

        self.assertEqual(code, 200)
        self.assertEqual(body["status"], "done")
        self.assertEqual(applicant.ocr_state, "done")
        self.assertEqual(applicant.partner_name, "Deniz Kaya")
        self.assertEqual(applicant.email_from, "deniz.kaya@example.com")
        self.assertEqual(applicant.partner_phone, "+90 532 555 0101")
        self.assertEqual(applicant.linkedin_profile, "https://linkedin.com/in/denizkaya")
        self.assertIn(self.python_tag, applicant.categ_ids)
        self.assertIn("Bilgisayar Mühendisliği", applicant.applicant_notes or "")
        self.assertIn("Anadolu Yazılım", applicant.applicant_notes or "")
