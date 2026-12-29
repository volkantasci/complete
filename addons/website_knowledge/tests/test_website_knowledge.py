# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import json

from odoo.exceptions import AccessError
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

    def test_published_article_cover_read_rule(self):
        """R36: internal non-members read published covers, not unpublished ones."""
        Users = self.env["res.users"].with_context(
            no_reset_password=True,
            knowledge_skip_onboarding_article=True,
        )
        member = Users.create(
            {
                "name": "Cover Member WK",
                "login": "cover_member_wk",
                "email": "cover_member_wk@example.test",
                "group_ids": [
                    (
                        6,
                        0,
                        [
                            self.env.ref("base.group_user").id,
                            self.env.ref("base.group_user_regular").id,
                        ],
                    )
                ],
            }
        )
        outsider = Users.create(
            {
                "name": "Cover Outsider WK",
                "login": "cover_outsider_wk",
                "email": "cover_outsider_wk@example.test",
                "group_ids": [
                    (
                        6,
                        0,
                        [
                            self.env.ref("base.group_user").id,
                            self.env.ref("base.group_user_regular").id,
                        ],
                    )
                ],
            }
        )
        att = (
            self.env["ir.attachment"]
            .with_user(member)
            .create({"name": "pub_cover.png", "raw": b"\x89PNG\r\n\x1a\npub"})
        )
        cover = (
            self.env["knowledge.cover"]
            .with_user(member)
            .create({"attachment_id": att.id})
        )
        article = (
            self.env["knowledge.article"]
            .with_user(member)
            .create(
                {
                    "name": "Published Cover Article",
                    "cover_image_id": cover.id,
                    "website_published": False,
                    "body": "<h1>Published Cover Article</h1>",
                    "internal_permission": "none",
                    "article_member_ids": [
                        (
                            0,
                            0,
                            {"partner_id": member.partner_id.id, "permission": "write"},
                        )
                    ],
                }
            )
        )
        # Unpublished: non-member outsider cannot read the cover.
        with self.assertRaises(AccessError):
            cover.with_user(outsider).check_access("read")
        # Published: the website bridge rule grants read access to internal users.
        article.write({"website_published": True})
        cover.with_user(outsider).check_access("read")
        # Write/create/delete are not widened by the published rule.
        with self.assertRaises(AccessError):
            cover.with_user(outsider).write({"attachment_id": att.id})
        with self.assertRaises(AccessError):
            cover.with_user(outsider).unlink()
        # Public visitor still fetches the cover through the public article page.
        self.authenticate(None, None)
        page = self.url_open(f"/knowledge/article/{article.id}")
        self.assertEqual(page.status_code, 200)
        self.assertIn(cover.attachment_url, page.text)
        cover_resp = self.url_open(cover.attachment_url)
        self.assertEqual(cover_resp.status_code, 200)

    def test_published_shared_article_readable_but_not_in_sidebar_tree(self):
        """R27: a published Shared/Private article stays readable but is not sidebar-listed."""
        Users = self.env["res.users"].with_context(
            no_reset_password=True,
            knowledge_skip_onboarding_article=True,
        )
        Group = [
            (6, 0, [self.env.ref("base.group_user").id, self.env.ref("base.group_user_regular").id])
        ]
        owner = Users.create(
            {
                "name": "Published Owner",
                "login": "published_owner_wk",
                "email": "published_owner_wk@example.test",
                "group_ids": Group,
            }
        )
        peer = Users.create(
            {
                "name": "Published Peer",
                "login": "published_peer_wk",
                "email": "published_peer_wk@example.test",
                "group_ids": Group,
            }
        )
        Article = self.env["knowledge.article"]
        shared = Article.with_user(owner).create(
            {
                "name": "Published Shared Guide",
                "body": "<h1>Published Shared Guide</h1>",
                "internal_permission": "none",
                "article_member_ids": [
                    (0, 0, {"partner_id": owner.partner_id.id, "permission": "write"}),
                    (0, 0, {"partner_id": peer.partner_id.id, "permission": "read"}),
                ],
            }
        )
        self.assertEqual(shared.category, "shared")
        shared.write({"website_published": True})
        outsider = Users.create(
            {
                "name": "Published Outsider",
                "login": "published_outsider_wk",
                "email": "published_outsider_wk@example.test",
                "group_ids": Group,
            }
        )
        self.assertEqual(shared.category, "shared")
        # Published shared article is readable by an internal non-member through
        # the website publication rule, but is not listed in their sidebar.
        shared.with_user(outsider).check_access("read")
        self.assertFalse(shared.with_user(outsider).user_has_access)
        sidebar = Article.with_user(outsider).get_sidebar_articles()
        self.assertNotIn(
            shared.id,
            {
                node["id"]
                for section in ("shared", "private", "workspace")
                for node in sidebar[section]
            },
        )
