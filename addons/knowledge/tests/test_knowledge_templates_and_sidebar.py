# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import json
from datetime import timedelta

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestKnowledgeTemplatesAndSidebar(TransactionCase):
    """Verify template gallery, sidebar RPCs, hidden search, trash lifecycle, and cover cleanup."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Users = cls.env["res.users"].with_context(
            no_reset_password=True,
            knowledge_skip_onboarding_article=True,
        )
        cls.writer = Users.create(
            {
                "name": "Template Writer",
                "login": "tpl_writer_k",
                "email": "tpl_writer_k@example.com",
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
        cls.peer = Users.create(
            {
                "name": "Workspace Peer",
                "login": "ws_peer_k",
                "email": "ws_peer_k@example.com",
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

    def test_template_gallery_instantiation_and_annexes(self):
        Article = self.env["knowledge.article"].with_user(self.writer)

        # Built-in gallery categories and templates are seeded
        gallery = Article.get_available_templates()
        categories = gallery.get("categories") or []
        self.assertGreaterEqual(len(categories), 5)
        total_templates = sum(len(cat.get("templates") or []) for cat in categories)
        self.assertGreaterEqual(total_templates, 15)

        # Instantiate a built-in template with sub-items and stages (e.g. Shared To-Do List)
        all_tpls = [tpl for cat in categories for tpl in cat["templates"]]
        todo_tpl = next(
            (t for t in all_tpls if "To-Do" in t["name"] or "Task" in t["name"]),
            all_tpls[0],
        )
        created_id = Article.create_article_from_template(todo_tpl["id"])
        created = Article.browse(created_id)
        self.assertTrue(created.exists())
        self.assertEqual(created.category, "private")
        self.assertEqual(created.origin_template_id.id, todo_tpl["id"])
        self.assertTrue(created.user_can_write)

        # Applying a template onto an existing empty article populates its body and icon
        blank = Article.create(
            {
                "name": "Blank Target",
                "internal_permission": "none",
                "article_member_ids": [
                    (0, 0, {"partner_id": self.writer.partner_id.id, "permission": "write"}),
                ],
            }
        )
        applied_id = blank.apply_template(all_tpls[0]["id"])
        self.assertEqual(applied_id, blank.id)
        self.assertTrue(blank.body)

        # Shared template gallery listing round-trip
        shared_source = Article.create(
            {
                "name": "Team RFC Template",
                "icon": "\U0001f4dc",
                "internal_permission": "write",
                "is_listed_in_templates_gallery": True,
                "body": "<h1>Team RFC Template</h1><h2>Context</h2><p>State the problem.</p>",
            }
        )
        refreshed = Article.get_available_templates()
        shared_ids = {t["id"] for t in refreshed.get("shared_templates") or []}
        self.assertIn(shared_source.id, shared_ids)

        # Template annexe discovery and on-demand loading
        parent_tpl = (
            self.env["knowledge.article"]
            .sudo()
            .create(
                {
                    "name": "Operations Kit",
                    "template_name": "Operations Kit",
                    "is_template": True,
                    "template_category_id": self.env["knowledge.article.template.category"]
                    .sudo()
                    .search([], limit=1)
                    .id,
                    "template_body": "<h1>Operations Kit</h1><p>Core playbook.</p>",
                }
            )
        )
        optional_annexe = (
            self.env["knowledge.article"]
            .sudo()
            .create(
                {
                    "name": "Incident Runbook Annexe",
                    "template_name": "Incident Runbook Annexe",
                    "template_description": "Optional on-call escalation matrix.",
                    "is_template": True,
                    "parent_id": parent_tpl.id,
                    "template_child_default_create": False,
                    "template_body": "<h1>Incident Runbook Annexe</h1><p>Escalation steps.</p>",
                }
            )
        )
        kit_id = Article.create_article_from_template(parent_tpl.id)
        kit = Article.browse(kit_id)
        self.assertFalse(kit.child_ids)

        suggested = kit.get_suggested_templates()
        self.assertEqual(len(suggested), 1)
        self.assertEqual(suggested[0]["id"], optional_annexe.id)
        self.assertFalse(suggested[0]["already_loaded"])

        annexe_child_id = kit.load_suggested_template(optional_annexe.id)
        annexe_child = Article.browse(annexe_child_id)
        self.assertEqual(annexe_child.parent_id, kit)
        suggested_after = kit.get_suggested_templates()
        self.assertTrue(suggested_after[0]["already_loaded"])

    def test_sidebar_hierarchy_hidden_workspace_and_move(self):
        Article = self.env["knowledge.article"].with_user(self.writer)

        root = Article.create(
            {
                "name": "Engineering Base",
                "icon": "\U0001f4d8",
                "internal_permission": "write",
                "body": "<h1>Engineering Base</h1><p>Root guide.</p>",
            }
        )
        child = Article.create(
            {
                "name": "Release Process",
                "icon": "\U0001f680",
                "parent_id": root.id,
                "body": "<h1>Release Process</h1><p>Deployment steps.</p>",
            }
        )
        grandchild = Article.create(
            {
                "name": "Hotfix Checklist",
                "parent_id": child.id,
                "body": "<h1>Hotfix Checklist</h1><p>Emergency patch procedure.</p>",
            }
        )

        # Hierarchy returns exact root -> child -> grandchild path
        chain = grandchild.get_article_hierarchy()
        self.assertEqual([node["id"] for node in chain], [root.id, child.id, grandchild.id])

        # Sidebar auto-unfolds ancestor chain when active_article_id is deep in tree
        sidebar = Article.get_sidebar_articles(active_article_id=grandchild.id)
        self.assertIn(root.id, sidebar["unfolded_ids"])
        self.assertIn(child.id, sidebar["unfolded_ids"])
        self.assertIn(root.id, sidebar["children_by_parent"])
        self.assertIn(child.id, sidebar["children_by_parent"])

        # Hidden workspace article appears in `$` search (hidden_mode=True) and joins on action_join
        hidden_ws = Article.create(
            {
                "name": "Unlisted Architecture Notes",
                "internal_permission": "write",
                "is_article_visible_by_everyone": False,
                "article_member_ids": [
                    (0, 0, {"partner_id": self.writer.partner_id.id, "permission": "write"}),
                ],
                "body": "<h1>Unlisted Architecture Notes</h1><p>Opt-in team notes.</p>",
            }
        )
        PeerArticle = self.env["knowledge.article"].with_user(self.peer)
        hidden_hits = PeerArticle.get_user_sorted_articles("Unlisted", hidden_mode=True)
        self.assertTrue(any(hit["id"] == hidden_ws.id for hit in hidden_hits))

        # Peer joins hidden workspace article -> becomes visible in Peer's sidebar
        PeerArticle.browse(hidden_ws.id).action_join()
        peer_sidebar = PeerArticle.get_sidebar_articles()
        peer_ws_ids = {node["id"] for node in peer_sidebar["workspace"]}
        self.assertIn(hidden_ws.id, peer_ws_ids)

        # Moving an article under one of its own descendants is blocked
        with self.assertRaises(ValidationError):
            root.move_to(parent_id=grandchild.id)

        # Valid reparenting moves grandchild directly under root
        grandchild.move_to(parent_id=root.id)
        self.assertEqual(grandchild.parent_id, root)

    def test_trash_restore_autovacuum_summary_and_cover(self):
        Article = self.env["knowledge.article"].with_user(self.writer)

        parent = Article.create(
            {
                "name": "Project Tracker",
                "internal_permission": "write",
                "body": (
                    "<h1>Project Tracker</h1><h2>Milestones</h2>"
                    "<div data-embedded='articleIndex'>Ignored Widget Text</div>"
                    "<p>Quarterly deliverables.</p>"
                ),
            }
        )
        # Summary spaces block elements cleanly and strips embedded widgets
        self.assertIn("Project Tracker Milestones Quarterly deliverables.", parent.summary)
        self.assertNotIn("Ignored Widget Text", parent.summary)

        stage_ids = parent.create_default_item_stages()
        item = Article.create(
            {
                "name": "Ship API v2",
                "parent_id": parent.id,
                "is_article_item": True,
                "stage_id": stage_ids[0],
            }
        )
        sub_article = Article.create(
            {
                "name": "Retrospective Notes",
                "parent_id": parent.id,
            }
        )

        # Trashing parent cascades to child article and child item
        parent.action_send_to_trash()
        self.assertFalse(parent.active)
        self.assertTrue(parent.to_delete)
        self.assertFalse(item.active)
        self.assertTrue(item.to_delete)
        self.assertFalse(sub_article.active)

        # Cannot restore an Article Item while its parent is still in Trash
        with self.assertRaises(ValidationError):
            item.with_context(active_test=False).action_unarchive()

        # Restoring a regular sub-article while parent stays trashed promotes it to root
        sub_article.with_context(active_test=False).action_unarchive()
        self.assertTrue(sub_article.active)
        self.assertFalse(sub_article.to_delete)
        self.assertFalse(sub_article.parent_id)

        # Restoring parent restores its trashed item too
        parent.with_context(active_test=False).action_unarchive()
        self.assertTrue(parent.active)
        self.assertTrue(item.active)

        # Autovacuum permanently purges trashed articles older than retention window
        expired = Article.create({"name": "Expired Draft", "internal_permission": "write"})
        expired.action_send_to_trash()
        self.env.flush_all()
        old_dt = fields.Datetime.now() - timedelta(days=45)
        self.env.cr.execute(
            "UPDATE knowledge_article SET write_date = %s WHERE id = %s",
            (old_dt, expired.id),
        )
        self.env.invalidate_all()
        self.env["knowledge.article"].sudo()._gc_trashed_articles()
        self.assertFalse(
            self.env["knowledge.article"]
            .sudo()
            .with_context(active_test=False)
            .browse(expired.id)
            .exists()
        )

        # Cover creation (raw attachment + base64 upload RPC) and embedded ID rewriting on copy
        svg = b"<svg xmlns='http://www.w3.org/2000/svg' width='16' height='16'></svg>"
        att = self.env["ir.attachment"].sudo().create({"name": "tile.svg", "raw": svg})
        # Cover ownership follows the creator under the cover access rules (R29):
        # the article writer must be the cover creator to link it to the article.
        cover = (
            self.env["knowledge.cover"]
            .with_user(self.writer)
            .create({"attachment_id": att.id})
        )
        self.assertTrue(cover.attachment_url)

        png_b64 = (
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk"
            "+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
        )
        uploaded = (
            self.env["knowledge.cover"]
            .with_user(self.writer)
            .create_from_upload("pixel.png", png_b64)
        )
        self.assertTrue(uploaded.get("id"))
        self.assertTrue(uploaded.get("attachment_url"))

        embedded = json.dumps(
            {
                "viewProps": {
                    "resModel": "knowledge.article",
                    "context": {"active_id": parent.id, "default_parent_id": parent.id},
                }
            }
        )
        parent.write(
            {
                "cover_image_id": cover.id,
                "body": (
                    "<h1>Project Tracker</h1>"
                    f"<div data-embedded='view' data-embedded-props='{embedded}'></div>"
                ),
            }
        )
        copied = parent.copy_batch()
        self.assertEqual(len(copied), 1)
        self.assertNotEqual(copied.id, parent.id)
        self.assertIn(str(copied.id), copied.body or "")

    def test_workspace_only_visibility_lifecycle(self):
        """R27: visible-by-everyone is workspace-only and resets on moves/forced writes."""
        Article = self.env["knowledge.article"].with_user(self.writer)
        outsider = (
            self.env["res.users"]
            .with_context(
                no_reset_password=True,
                knowledge_skip_onboarding_article=True,
            )
            .create(
                {
                    "name": "Outsider Reader K",
                    "login": "outsider_reader_k",
                    "email": "outsider_reader_k@example.com",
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
        )
        OutsiderArticle = self.env["knowledge.article"].with_user(outsider)
        root = Article.create(
            {
                "name": "Visible Workspace Root",
                "internal_permission": "write",
                "is_article_visible_by_everyone": True,
            }
        )
        child = Article.create(
            {"name": "Visible Workspace Child", "parent_id": root.id}
        )
        self.assertTrue(root.is_article_visible_by_everyone)
        self.assertTrue(child.is_article_visible_by_everyone)

        # Non-member outsider sees it in sidebar and via visibility search.
        outsider_sidebar = OutsiderArticle.get_sidebar_articles(unfolded_ids=[root.id])
        self.assertIn(root.id, {n["id"] for n in outsider_sidebar["workspace"]})
        self.assertIn(
            child.id,
            {n["id"] for n in outsider_sidebar["children_by_parent"].get(root.id, [])},
        )
        self.assertTrue(
            OutsiderArticle.search([("id", "=", root.id), ("is_article_visible", "=", True)])
        )

        # Shared requires at least two active members: writer keeps edit rights,
        # peer joins as reader.
        root.invite_members(self.peer.partner_id, "read")
        root.invite_members(self.writer.partner_id, "write")
        root.move_to(category="shared")
        root.invalidate_recordset(["category", "is_article_visible_by_everyone"])
        child.invalidate_recordset(["category", "is_article_visible_by_everyone"])
        self.assertEqual(root.category, "shared")
        self.assertFalse(root.is_article_visible_by_everyone)
        self.assertFalse(child.is_article_visible_by_everyone)

        # Non-member sidebar no longer lists the shared article, even when
        # forced visible-by-everyone or published.
        root.write({"is_article_visible_by_everyone": True})
        root.invalidate_recordset(["is_article_visible_by_everyone"])
        self.assertFalse(root.is_article_visible_by_everyone)
        self.assertFalse(
            OutsiderArticle.search([("id", "=", child.id), ("is_article_visible", "=", True)])
        )
        outsider_sidebar = OutsiderArticle.get_sidebar_articles()
        self.assertNotIn(root.id, {n["id"] for n in outsider_sidebar["shared"]})

        # Staying in workspace / adding a member keeps the flag true and listed.
        ws_root = Article.create(
            {
                "name": "Stay Workspace Root",
                "internal_permission": "write",
                "is_article_visible_by_everyone": True,
            }
        )
        self.assertTrue(ws_root.is_article_visible_by_everyone)
        ws_root.invite_members(self.peer.partner_id, "read")
        ws_root.invalidate_recordset(["is_article_visible_by_everyone"])
        self.assertTrue(ws_root.is_article_visible_by_everyone)
        self.assertIn(
            ws_root.id,
            {n["id"] for n in OutsiderArticle.get_sidebar_articles()["workspace"]},
        )
