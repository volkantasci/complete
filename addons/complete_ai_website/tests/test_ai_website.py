# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Tests for complete_ai_website: SEO Fill with AI model, controller, and permissions."""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

from odoo.exceptions import UserError
from odoo.tests import HttpCase, TransactionCase, tagged


def _mock_response(payload, status_code=200):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = payload
    resp.text = json.dumps(payload)
    return resp


def _completion(text: str) -> dict:
    return {
        "jsonrpc": "2.0",
        "id": "1",
        "result": {
            "result": {
                "role": "assistant",
                "content": [{"type": "text", "text": text}],
            }
        },
    }


SEO_JSON = {
    "title": "Endüstriyel ERP Çözümü | Anadolu",
    "description": (
        "Anadolu Teknoloji, üretim ve lojistik şirketleri için uçtan uca ERP kurulumu, "
        "danışmanlık ve 7/24 destek sunar. Hemen teklif alın."
    ),
    "keywords": ["ERP", "üretim yazılımı", "ERP", "lojistik yazılımı", "danışmanlık"],
}


@tagged("post_install", "-at_install")
class TestCompleteAiWebsite(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        params = cls.env["ir.config_parameter"].sudo()
        params.set_str("complete_ai_gateway.endpoint", "http://ai-gateway.local:8000")
        params.set_int("complete_ai_gateway.timeout", 30)
        cls.website = cls.env["website"].search([], limit=1) or cls.env["website"].create(
            {"name": "AI Test Site"}
        )
        cls.page = cls.env["website.page"].create(
            {
                "name": "Services Page",
                "url": "/ai-seo-services",
                "website_id": cls.website.id,
                "type": "qweb",
                "arch": (
                    "<t t-name=\"ai.seo.test.page\"><h1>ERP Kurulum Hizmeti</h1>"
                    "<p>Anadolu Teknoloji, üretim ve lojistik şirketleri için ERP kurar.</p>"
                    "<h2>Danışmanlık ve Destek</h2><p>7/24 destek.</p></t>"
                ),
            }
        )

    def test_01_generate_seo_uses_gateway_completion_and_normalizes(self):
        with patch(
            "odoo.addons.complete_ai_gateway.models.ai_gateway.requests.post",
            return_value=_mock_response(_completion(json.dumps(SEO_JSON, ensure_ascii=False))),
        ) as mock_post:
            result = self.env["complete.ai.website.seo"].generate_seo(
                "website.page", self.page.id
            )
        self.assertEqual(mock_post.call_count, 1)
        self.assertEqual(
            mock_post.call_args.args[0],
            "http://ai-gateway.local:8000/api/odoo_ai/1/get_completions_sync",
        )
        params = mock_post.call_args.kwargs["json"]["params"]
        self.assertIn("ERP Kurulum Hizmeti", params["messages"][0]["content"])
        self.assertIn("7/24 destek", params["messages"][0]["content"])
        self.assertEqual(params["schema"]["required"], ["title", "description", "keywords"])
        self.assertTrue(params["instructions"])
        self.assertEqual(result["title"], SEO_JSON["title"])
        self.assertTrue(50 <= len(result["description"]) <= 160)
        # Normalized: duplicates removed, at most 7 keywords
        self.assertEqual(
            result["keywords"],
            ["ERP", "üretim yazılımı", "lojistik yazılımı", "danışmanlık"],
        )
        log = self.env["complete.ai.log"].search([("operation", "=", "complete_sync")], limit=1)
        self.assertTrue(log)
        self.assertEqual(log.res_model, "website.page")
        self.assertEqual(log.res_id, self.page.id)

    def test_02_apply_seo_writes_fields(self):
        applied = self.env["complete.ai.website.seo"].apply_seo(
            "website.page", self.page.id, SEO_JSON
        )
        self.assertEqual(self.page.website_meta_title, SEO_JSON["title"])
        self.assertIn("ERP", self.page.website_meta_keywords)
        self.assertEqual(self.page.website_meta_description[:5], "Anado")
        self.assertTrue(self.page.is_seo_optimized)
        self.assertIn("website_meta_keywords", applied)

    def test_03_backend_action_on_website_page(self):
        with patch(
            "odoo.addons.complete_ai_gateway.models.ai_gateway.requests.post",
            return_value=_mock_response(_completion(json.dumps(SEO_JSON, ensure_ascii=False))),
        ):
            action = self.page.action_complete_ai_fill_seo()
        self.assertEqual(action["tag"], "display_notification")
        self.assertEqual(action["params"]["type"], "success")
        self.assertEqual(self.page.view_id.website_meta_title, SEO_JSON["title"])
        self.assertIn("description", action["params"]["message"])

    def test_04_invalid_json_and_empty_content_raise(self):
        with patch(
            "odoo.addons.complete_ai_gateway.models.ai_gateway.requests.post",
            return_value=_mock_response(_completion("not json at all")),
        ):
            with self.assertRaises(UserError):
                self.env["complete.ai.website.seo"].generate_seo("website.page", self.page.id)

        empty = self.env["website.page"].create(
            {
                "name": "",
                "url": "/ai-seo-empty",
                "website_id": self.website.id,
                "type": "qweb",
                "arch": "<t t-name=\"ai.seo.empty\"/>",
            }
        )
        with patch(
            "odoo.addons.complete_ai_gateway.models.ai_gateway.requests.post",
        ) as mock_post:
            with self.assertRaises(UserError):
                self.env["complete.ai.website.seo"].generate_seo("website.page", empty.id)
        self.assertEqual(mock_post.call_count, 0)

    def test_05_permissions_deny_non_editor_without_write_access(self):
        internal = self.env["res.users"].create(
            {
                "name": "Plain Internal",
                "login": "ai_seo_plain_internal",
                "group_ids": [(6, 0, [self.env.ref("base.group_user").id])],
            }
        )
        self.assertFalse(internal.has_group("website.group_website_restricted_editor"))
        with self.assertRaises(UserError):
            self.env["complete.ai.website.seo"].with_user(internal).generate_seo(
                "website.page", self.page.id
            )

    def test_06_model_without_seo_fields_rejected(self):
        partner = self.env["res.partner"].create({"name": "Not SEO"})
        with self.assertRaises(UserError):
            self.env["complete.ai.website.seo"].generate_seo("res.partner", partner.id)

    def test_07_fenced_json_is_accepted(self):
        fenced = (
            "```json\n"
            + json.dumps({"title": "T", "description": "D", "keywords": ["a"]})
            + "\n```"
        )
        with patch(
            "odoo.addons.complete_ai_gateway.models.ai_gateway.requests.post",
            return_value=_mock_response(_completion(fenced)),
        ):
            result = self.env["complete.ai.website.seo"].generate_seo("website.page", self.page.id)
        self.assertEqual(result["title"], "T")
        self.assertEqual(result["keywords"], ["a"])


@tagged("post_install", "-at_install")
class TestCompleteAiWebsiteHttp(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        params = cls.env["ir.config_parameter"].sudo()
        params.set_str("complete_ai_gateway.endpoint", "http://ai-gateway.local:8000")
        params.set_int("complete_ai_gateway.timeout", 30)

    def _post_json(self, path, payload):
        resp = self.url_open(
            path,
            data=json.dumps({"jsonrpc": "2.0", "method": "call", "params": payload, "id": 1}),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(resp.status_code, 200)
        return json.loads(resp.text)

    def test_01_generate_and_apply_seo_routes(self):
        self.authenticate("admin", "admin")
        website = self.env["website"].search([], limit=1) or self.env["website"].create(
            {"name": "HTTP Site"}
        )
        page = self.env["website.page"].create(
            {
                "name": "HTTP SEO Page",
                "url": "/ai-seo-http",
                "website_id": website.id,
                "type": "qweb",
                "arch": (
                    "<t t-name=\"ai.seo.http.page\"><h1>Bulut ERP</h1>"
                    "<p>Bulut tabanlı ERP çözümü.</p></t>"
                ),
            }
        )
        payload = {"res_model": "website.page", "res_id": page.id}
        with patch(
            "odoo.addons.complete_ai_gateway.models.ai_gateway.requests.post",
            return_value=_mock_response(_completion(json.dumps(SEO_JSON, ensure_ascii=False))),
        ):
            envelope = self._post_json("/complete_ai_website/generate_seo", payload)
        self.assertNotIn("error", envelope, envelope.get("error"))
        result = envelope["result"]
        self.assertEqual(result["title"], SEO_JSON["title"])
        self.assertTrue(result["keywords"])

        applied = self._post_json(
            "/complete_ai_website/apply_seo", {**payload, "values": result}
        )["result"]
        self.assertIn("website_meta_title", applied)
        page.invalidate_recordset()
        self.assertEqual(page.website_meta_title, SEO_JSON["title"])

    def test_02_route_rejects_plain_internal_user(self):
        website = self.env["website"].search([], limit=1) or self.env["website"].create(
            {"name": "HTTP Site 2"}
        )
        page = self.env["website.page"].create(
            {
                "name": "Plain SEO Page",
                "url": "/ai-seo-http-plain",
                "website_id": website.id,
                "type": "qweb",
                "arch": "<t t-name=\"ai.seo.http.plain\"><h1>Plain</h1></t>",
            }
        )
        internal = self.env["res.users"].create(
            {
                "name": "SEO Plain HTTP",
                "login": "ai_seo_http_plain",
                "password": "ai_seo_http_plain",
                "group_ids": [(6, 0, [self.env.ref("base.group_user").id])],
            }
        )
        self.authenticate(internal.login, "ai_seo_http_plain")
        envelope = self._post_json(
            "/complete_ai_website/generate_seo",
            {"res_model": "website.page", "res_id": page.id},
        )
        self.assertIn("error", envelope)
        message = envelope["error"]["data"]["message"]
        self.assertIn("permission", message.lower())
