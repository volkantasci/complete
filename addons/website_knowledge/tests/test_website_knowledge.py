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

    def _call_portal_counters(self):
        resp = self.url_open(
            "/my/counters",
            data=json.dumps(
                {
                    "jsonrpc": "2.0",
                    "method": "call",
                    "params": {"counters": {"knowledge_count": "data"}},
                    "id": 2,
                }
            ),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(resp.status_code, 200)
        return json.loads(resp.text)["result"]

    def test_portal_counter_excludes_web_only_articles(self):
        portal_group = self.env.ref("base.group_portal")
        portal_user = self.env["res.users"].create(
            {
                "name": "Portal Reader",
                "login": "portal_reader_wk_test",
                "password": "portal_reader_wk_test",
                "email": "portal_reader_wk@example.test",
                "group_ids": [(6, 0, [portal_group.id])],
            }
        )
        Article = self.env["knowledge.article"]
        Article.create(
            {
                "name": "Public FAQ Only",
                "body": "<p>Visible on web without direct invitation</p>",
                "website_published": True,
                "internal_permission": "write",
            }
        )
        self.authenticate(portal_user.login, portal_user.login)
        before = self._call_portal_counters()
        self.assertEqual(before.get("knowledge_count"), 0)

        Article.create(
            {
                "name": "Direct Portal Memo",
                "body": "<p>Shared directly with portal member</p>",
                "website_published": False,
                "category": "private",
                "internal_permission": "none",
                "article_member_ids": [
                    (0, 0, {"partner_id": self.env.user.partner_id.id, "permission": "write"}),
                    (0, 0, {"partner_id": portal_user.partner_id.id, "permission": "read"}),
                ],
            }
        )
        after = self._call_portal_counters()
        self.assertGreaterEqual(after.get("knowledge_count", 0), 1)
