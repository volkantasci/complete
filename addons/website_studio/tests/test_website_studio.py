# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo.tests.common import HttpCase, tagged


@tagged("post_install", "-at_install")
class TestWebsiteStudio(HttpCase):
    def test_model_page_generation_and_public_listing(self):
        model_rec = self.env["ir.model"].search([("model", "=", "res.partner.category")], limit=1)
        page = (
            self.env["website.controller.page"]
            .with_context(
                {
                    "website_studio.create_page": True,
                    "default_model": "res.partner.category",
                    "default_use_menu": True,
                    "default_auto_single_page": True,
                }
            )
            .create(
                {
                    "name": "Directory Tags",
                    "model_id": model_rec.id,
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
