# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import json

from odoo.tests.common import HttpCase, tagged


@tagged("post_install", "-at_install")
class TestWebsiteStudio(HttpCase):
    def _post_json(self, path, payload):
        resp = self.url_open(
            path,
            data=json.dumps({"jsonrpc": "2.0", "method": "call", "params": payload, "id": 1}),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(resp.status_code, 200)
        return json.loads(resp.text)["result"]

    def test_model_page_generation_and_public_listing(self):
        ir_model = self.env["ir.model"].search([("model", "=", "res.partner.category")], limit=1)
        ctx = {
            "website_studio.create_page": True,
            "default_model": "res.partner.category",
            "default_use_menu": True,
            "default_auto_single_page": True,
        }
        page = (
            self.env["website.controller.page"]
            .with_context(ctx)
            .create(
                {
                    "name": "Directory Tags",
                    "model_id": ir_model.id,
                    "website_published": True,
                }
            )
        )
        self.assertTrue(page.view_id)
        self.assertTrue(page.record_view_id)
        self.assertNotIn("studio_placeholder", page.view_id.arch or "")
        self.assertNotIn("studio_placeholder", page.record_view_id.arch or "")
        self.assertIn("x_studio_website_description", self.env["res.partner.category"]._fields)
        self.assertTrue(page.menu_ids)
        self.assertFalse(page.use_menu)
        self.assertFalse(page.auto_single_page)

        self.env["res.partner.category"].create({"name": "Platinum Member"})
        resp = self.url_open(f"/model/{page.name_slugified}")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("Directory Tags", resp.text)

    def test_studio_form_and_flag_endpoints(self):
        self.authenticate("admin", "admin")
        flags = self._post_json("/website_studio/get_model_flags", {"res_model": "res.partner"})
        self.assertTrue(flags["is_concrete"])
        self.assertFalse(flags["transient"])

        selectable = self._post_json("/website_studio/get_selectable_model_ids", {})
        self.assertTrue(len(selectable) > 0)

        created = self._post_json(
            "/website_studio/create_form", {"res_model": "res.partner.category"}
        )
        self.assertTrue(created.get("url"))

        forms = self._post_json("/website_studio/get_forms", {"res_model": "res.partner.category"})
        self.assertTrue(any(item["url"] == created["url"] for item in forms))

        pages_info = self._post_json(
            "/website_studio/get_website_pages", {"res_model": "res.partner.category"}
        )
        self.assertIn("pages", pages_info)
        self.assertIn("websites", pages_info)
