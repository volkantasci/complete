# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import json

from markupsafe import Markup
from odoo.exceptions import ValidationError
from odoo.tests import HttpCase, tagged


@tagged("post_install", "-at_install")
class TestKnowledgeHttpAndPortal(HttpCase):
    """Verify Knowledge HTTP/JSON-RPC routes, HMAC invitations, threads, and Portal isolation."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Users = cls.env["res.users"].with_context(
            no_reset_password=True,
            knowledge_skip_onboarding_article=True,
        )
        cls.internal_user = Users.create(
            {
                "name": "Knowledge Engineer",
                "login": "knowledge_eng_http",
                "password": "knowledge_eng_http",
                "email": "knowledge_eng_http@example.com",
                "group_ids": [
                    (
                        6,
                        0,
                        [
                            cls.env.ref("base.group_user").id,
                            cls.env.ref("base.group_user_regular").id,
                        ],
                    )
                ],
            }
        )
        cls.portal_user = Users.create(
            {
                "name": "Portal Tester",
                "login": "portal_tester_k",
                "password": "portal_tester_k",
                "email": "portal_tester_k@example.com",
                "group_ids": [(6, 0, [cls.env.ref("base.group_portal").id])],
            }
        )
        cls.external_partner = cls.env["res.partner"].create(
            {"name": "Unregistered Invite Guest", "email": "unreg_guest@example.com"}
        )

    def _jsonrpc_call(self, route, params):
        res = self.url_open(
            route,
            data=json.dumps({"jsonrpc": "2.0", "method": "call", "params": params}),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(res.status_code, 200)
        return res.json()

    def test_routes_portal_access_and_hmac_invite(self):
        Article = self.env["knowledge.article"]
        ws = Article.create(
            {
                "name": "Internal Handbook",
                "internal_permission": "write",
                "body": "<h1>Internal Handbook</h1><p>Internal engineering standards.</p>",
            }
        )
        private_admin = Article.create(
            {
                "name": "Admin Secret Draft",
                "internal_permission": "none",
                "body": "<h1>Admin Secret Draft</h1><p>Strictly confidential.</p>",
                "article_member_ids": [
                    (0, 0, {"partner_id": self.env.user.partner_id.id, "permission": "write"}),
                ],
            }
        )
        shared = Article.create(
            {
                "name": "Partner Catalog",
                "internal_permission": "none",
                "body": "<h1>Partner Catalog</h1><h2>Overview</h2><p>Shared portal reference.</p>",
                "article_member_ids": [
                    (0, 0, {"partner_id": self.env.user.partner_id.id, "permission": "write"}),
                    (0, 0, {"partner_id": self.portal_user.partner_id.id, "permission": "write"}),
                    (0, 0, {"partner_id": self.external_partner.id, "permission": "read"}),
                ],
            }
        )
        ext_member = shared.article_member_ids.filtered(
            lambda m: m.partner_id == self.external_partner
        )
        invite_hash = ext_member._get_invitation_hash()

        # Public unregistered external invitee -> redirected to /web/signup with token
        res_invite = self.url_open(
            f"/knowledge/article/invite/{ext_member.id}/{invite_hash}",
            allow_redirects=False,
        )
        self.assertEqual(res_invite.status_code, 303)
        self.assertIn("/web/signup", res_invite.headers.get("Location", ""))
        self.assertIn("token=", res_invite.headers.get("Location", ""))

        # Invalid HMAC hash -> 403
        res_bad = self.url_open(
            f"/knowledge/article/invite/{ext_member.id}/invalid-hash",
            allow_redirects=False,
        )
        self.assertEqual(res_bad.status_code, 403)

        # Portal user cannot access unshared Workspace or Admin Private articles (403)
        self.authenticate("portal_tester_k", "portal_tester_k")
        self.assertEqual(
            self.url_open(f"/knowledge/article/{ws.id}", allow_redirects=False).status_code,
            403,
        )
        self.assertEqual(
            self.url_open(
                f"/knowledge/article/{private_admin.id}", allow_redirects=False
            ).status_code,
            403,
        )

        # Portal user CAN open shared article standalone Portal WebClient (200)
        res_ok = self.url_open(f"/knowledge/article/{shared.id}", allow_redirects=False)
        self.assertEqual(res_ok.status_code, 200)
        self.assertIn("o_knowledge_portal_webclient", res_ok.text)
        self.assertIn("knowledge_portal_mode", res_ok.text)
        self.assertIn("knowledge_form_view_id", res_ok.text)
        self.assertIn("odoo.loadMenusPromise", res_ok.text)

        # Portal /knowledge/home renders standalone webclient cleanly
        res_portal_home = self.url_open("/knowledge/home", allow_redirects=False)
        self.assertEqual(res_portal_home.status_code, 200)
        self.assertIn("o_knowledge_portal_webclient", res_portal_home.text)

        # Non-internal user visiting /odoo/knowledge/<id> redirects to /knowledge/article/<id>
        res_redir = self.url_open(f"/odoo/knowledge/{shared.id}", allow_redirects=False)
        self.assertEqual(res_redir.status_code, 303)
        self.assertTrue(
            res_redir.headers.get("Location", "").endswith(f"/knowledge/article/{shared.id}")
        )

        # Portal user visiting /odoo/knowledge redirects to /knowledge/home
        res_home_redir = self.url_open("/odoo/knowledge", allow_redirects=False)
        self.assertEqual(res_home_redir.status_code, 303)
        self.assertTrue(res_home_redir.headers.get("Location", "").endswith("/knowledge/home"))

        # Portal user cannot call add_random_cover
        cover_err = self._jsonrpc_call(
            f"/knowledge/article/{shared.id}/add_random_cover",
            {"query": "mountains"},
        )
        self.assertIn("error", cover_err)

        # Portal user can create comment thread on shared article and post safely
        portal_thread_rpc = self._jsonrpc_call(
            "/knowledge/thread/create",
            {"article_id": shared.id, "article_anchor_text": "Shared portal reference."},
        )
        portal_thread_id = portal_thread_rpc.get("result", {}).get("id")
        self.assertTrue(portal_thread_id)

        portal_thread = (
            self.env["knowledge.article.thread"]
            .with_user(self.portal_user)
            .browse(portal_thread_id)
        )
        self.assertFalse(portal_thread._creation_message())
        posted = portal_thread.message_post(
            body=Markup("<p>Portal question on catalog</p>"),
            author_id=self.env.user.partner_id.id,  # must be forced to portal user
            subject="Ignored subject",
        )
        self.assertEqual(posted.message_type, "comment")
        self.assertEqual(posted.author_id, self.portal_user.partner_id)

    def test_internal_routes_threads_and_link_preview(self):
        Article = self.env["knowledge.article"]
        svg = b"<svg xmlns='http://www.w3.org/2000/svg' width='10' height='10'></svg>"
        att = self.env["ir.attachment"].create({"name": "preview_banner.svg", "raw": svg})
        cover = self.env["knowledge.cover"].create({"attachment_id": att.id})

        ws = Article.create(
            {
                "name": "Architecture Playbook",
                "icon": "\U0001f4d8",
                "cover_image_id": cover.id,
                "internal_permission": "write",
                "body": "<h1>Architecture Playbook</h1><h2>Overview</h2><p>Service boundaries.</p>",
            }
        )

        self.authenticate("admin", "admin")

        # Internal /knowledge/home redirects to /odoo/knowledge/<id>
        res_home = self.url_open("/knowledge/home", allow_redirects=False)
        self.assertEqual(res_home.status_code, 303)
        self.assertIn("/odoo/knowledge/", res_home.headers.get("Location", ""))

        # Internal /knowledge/article/<id>?show_resolved_threads=1 redirects to resolved action
        res_resolved_url = self.url_open(
            f"/knowledge/article/{ws.id}?show_resolved_threads=1",
            allow_redirects=False,
        )
        self.assertEqual(res_resolved_url.status_code, 303)
        self.assertIn(
            f"/odoo/action-knowledge.knowledge_article_action_form_show_resolved/{ws.id}",
            res_resolved_url.headers.get("Location", ""),
        )

        # Link preview returns article metadata with spaced summary and cover URL
        preview_rpc = self._jsonrpc_call(
            "/html_editor/link_preview_internal",
            {"preview_url": f"http://localhost/knowledge/article/{ws.id}"},
        )
        preview = preview_rpc.get("result") or {}
        self.assertEqual(preview.get("display_name"), ws.display_name)
        self.assertIn("Architecture Playbook Overview", preview.get("description", ""))
        self.assertTrue(preview.get("image_url"))

        # Thread creation, mention filtering, single-record resolve guard, and HMAC resolve
        rpc_res = self._jsonrpc_call(
            "/knowledge/thread/create",
            {
                "article_id": ws.id,
                "article_anchor_text": "Service boundaries.",
            },
        )
        thread_data = rpc_res.get("result")
        self.assertTrue(thread_data and thread_data.get("id"))
        thread = self.env["knowledge.article.thread"].browse(thread_data["id"])

        # Mention filtering only notifies explicitly mentioned partners
        msg = thread.message_post(
            body=Markup("<p>Please review @Knowledge Engineer</p>"),
            partner_ids=[self.internal_user.partner_id.id],
        )
        recipients = thread._notify_get_recipients(msg)
        self.assertTrue(all(r.get("id") == self.internal_user.partner_id.id for r in recipients))

        # Batch resolve on >1 threads must raise ValidationError
        second_thread = self.env["knowledge.article.thread"].create(
            {"article_id": ws.id, "article_anchor_text": "Overview"}
        )
        with self.assertRaises(ValidationError):
            (thread | second_thread).write({"is_resolved": True})

        # Missing params -> 400; invalid token -> 403; valid token -> 303 + resolved
        self.assertEqual(
            self.url_open("/knowledge/thread/resolve", allow_redirects=False).status_code,
            400,
        )
        self.assertEqual(
            self.url_open(
                f"/knowledge/thread/resolve?res_id={thread.id}&token=badtoken",
                allow_redirects=False,
            ).status_code,
            403,
        )
        resolve_token = thread._get_resolve_token()
        res_resolve = self.url_open(
            f"/knowledge/thread/resolve?res_id={thread.id}&token={resolve_token}",
            allow_redirects=False,
        )
        self.assertEqual(res_resolve.status_code, 303)
        thread.invalidate_recordset()
        self.assertTrue(thread.is_resolved)
