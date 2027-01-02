# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64
import re

from odoo.addons.sign.models.sign_pdf_utils import generate_sample_contract_pdf
from odoo.tests import HttpCase, TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestWebsiteSign(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.entry = cls.env["website.sign.template"].search([], limit=1)

    def test_auto_install_and_seed(self):
        modules = self.env["ir.module.module"].sudo()
        for name in ("website", "sign", "website_sign"):
            mod = modules.search([("name", "=", name)], limit=1)
            self.assertEqual(mod.state, "installed", f"{name} should be installed")
        self.assertTrue(self.entry, "a seeded website signature entry should exist")
        self.assertTrue(self.entry.active)
        self.assertEqual(self.entry.origin, "template")
        self.assertTrue(self.entry.template_id)

    def test_prepare_request_from_existing_template(self):
        signer_name = "Web Visitor One"
        signer_email = "web.visitor.one@example.test"
        request, item = self.entry._website_sign_prepare_request(
            name=signer_name, email=signer_email
        )
        self.assertTrue(request.exists())
        self.assertEqual(request.template_id, self.entry.template_id)
        self.assertEqual(request.state, "sent")
        self.assertEqual(len(request.request_item_ids), 1)
        self.assertEqual(item.partner_id.email, signer_email)
        self.assertEqual(item.signer_email, signer_email)
        # The public signer page resolves this request item by access token.
        self.assertTrue(item.access_token)

    def test_prepare_request_from_website_document(self):
        pdf_b64 = base64.b64encode(
            generate_sample_contract_pdf("Website One-time NDA")
        ).decode("ascii")
        entry = self.env["website.sign.template"].create(
            {
                "name": "Website NDA",
                "origin": "website",
                "website_document": pdf_b64,
                "website_document_name": "Website-NDA.pdf",
            }
        )
        request, item = entry._website_sign_prepare_request(
            name="Web Visitor Two", email="web.visitor.two@example.test"
        )
        self.assertTrue(request.exists())
        self.assertTrue(request.template_id.is_one_time_request)
        self.assertEqual(len(request.template_id.document_ids), 1)
        self.assertEqual(len(request.request_item_ids), 1)
        self.assertEqual(item.signer_email, "web.visitor.two@example.test")

    def test_config_parameter_flag(self):
        params = self.env["ir.config_parameter"].sudo()
        params.set_bool("website_sign.enabled", False)
        self.assertFalse(params.get_bool("website_sign.enabled", True))
        params.set_bool("website_sign.enabled", True)
        self.assertTrue(params.get_bool("website_sign.enabled", True))


@tagged("post_install", "-at_install")
class TestWebsiteSignHttp(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.entry = cls.env["website.sign.template"].search([], limit=1)

    def test_get_page_renders_form(self):
        self.authenticate(None, None)
        response = self.url_open("/sign/request")
        self.assertEqual(response.status_code, 200)
        body = response.text
        self.assertIn("o_wsign_form", body)
        self.assertIn(self.entry.name, body)
        self.assertNotIn("{{sign_document_url}}", body)

    def test_post_creates_request_and_returns_signing_link(self):
        self.authenticate(None, None)
        self.url_open("/web/login")  # warm up the session cookie
        page = self.url_open("/sign/request")
        match = re.search(r'name="csrf_token" value="([^"]+)"', page.text)
        self.assertTrue(match, "the website sign form must expose a CSRF token")
        csrf_token = match.group(1)
        response = self.url_open(
            "/sign/request",
            data={
                "csrf_token": csrf_token,
                "template_id": str(self.entry.id),
                "name": "Web Visitor Three",
                "email": "web.visitor.three@example.test",
                "accepted_terms": "1",
            },
            allow_redirects=False,
        )
        self.assertEqual(
            response.status_code, 200, "POST /sign/request should render the confirmation"
        )
        body = response.text
        self.assertIn("o_wsign_done", body)
        link = re.search(r'href="(/sign/document/\d+/[^"]+)"', body)
        self.assertTrue(link, "the confirmation page must contain the signing link")
        sign_url = link.group(1)
        request = self.env["sign.request"].sudo().search([], order="id desc", limit=1)
        self.assertIn(str(request.id), sign_url)
        public_page = self.url_open(sign_url)
        self.assertEqual(public_page.status_code, 200)
        self.assertIn("o_sign_public_root", public_page.text)

    def test_post_validation_errors_keep_form(self):
        self.authenticate(None, None)
        page = self.url_open("/sign/request")
        match = re.search(r'name="csrf_token" value="([^"]+)"', page.text)
        self.assertTrue(match)
        response = self.url_open(
            "/sign/request",
            data={
                "csrf_token": match.group(1),
                "template_id": str(self.entry.id),
                "name": "",
                "email": "not-an-email",
            },
            allow_redirects=False,
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("o_wsign_errors", response.text)
        self.assertIn("o_wsign_form", response.text)
        self.assertNotIn("o_wsign_done", response.text)

    def test_disabled_flag_blocks_request_creation(self):
        self.authenticate(None, None)
        self.env["ir.config_parameter"].sudo().set_bool("website_sign.enabled", False)
        try:
            page = self.url_open("/sign/request")
            match = re.search(r'name="csrf_token" value="([^"]+)"', page.text)
            self.assertTrue(match)
            before = self.env["sign.request"].sudo().search_count([])
            response = self.url_open(
                "/sign/request",
                data={
                    "csrf_token": match.group(1),
                    "template_id": str(self.entry.id),
                    "name": "Web Visitor Four",
                    "email": "web.visitor.four@example.test",
                    "accepted_terms": "1",
                },
                allow_redirects=False,
            )
            self.assertEqual(response.status_code, 200)
            self.assertIn("o_wsign_errors", response.text)
            self.assertEqual(self.env["sign.request"].sudo().search_count([]), before)
        finally:
            self.env["ir.config_parameter"].sudo().set_bool("website_sign.enabled", True)
