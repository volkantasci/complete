# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import json

from odoo.tests.common import HttpCase, tagged


@tagged("post_install", "-at_install")
class TestWebsiteKnowledge(HttpCase):
    def test_publish_cascade_and_public_isolation(self):
        Article = self.env["knowledge.article"]
        root = Article.create({"name": "Guide Root", "body": "<p>Overview text</p>"})
        child = Article.create(
            {"name": "Guide Child", "parent_id": root.id, "body": "<p>Child body keyword77</p>"}
        )
        grandchild = Article.create(
            {"name": "Guide Leaf", "parent_id": child.id, "body": "<p>Leaf details</p>"}
        )
        secret = Article.create(
            {"name": "Secret Runbook", "body": "<p>Internal only</p>", "website_published": False}
        )

        root.write({"website_published": True})
        self.assertTrue(child.website_published)
        self.assertTrue(grandchild.website_published)

        child_b = Article.create({"name": "Guide Sibling", "parent_id": root.id})
        self.assertTrue(child_b.website_published)

        ok_resp = self.url_open(f"/knowledge/article/{root.id}")
        self.assertEqual(ok_resp.status_code, 200)
        self.assertIn("Guide Root", ok_resp.text)

        secret_resp = self.url_open(f"/knowledge/article/{secret.id}", allow_redirects=False)
        self.assertIn(secret_resp.status_code, (302, 303))
        self.assertIn("/web/login", secret_resp.headers.get("Location", ""))

        missing_resp = self.url_open("/knowledge/article/99999999")
        self.assertEqual(missing_resp.status_code, 404)

        rpc_search = self.url_open(
            "/knowledge/public/search",
            data=json.dumps(
                {
                    "jsonrpc": "2.0",
                    "method": "call",
                    "params": {"subsite_root_id": root.id, "search_value": "keyword77"},
                    "id": 1,
                }
            ),
            headers={"Content-Type": "application/json"},
        )
        hits = json.loads(rpc_search.text)["result"]
        self.assertTrue(any(h["id"] == child.id for h in hits))
        for hit in hits:
            self.assertNotIn("is_user_favorite", hit)
            self.assertNotIn("root_article_id", hit)

        root.write({"website_published": False})
        self.assertFalse(child.website_published)
        self.assertFalse(grandchild.website_published)
