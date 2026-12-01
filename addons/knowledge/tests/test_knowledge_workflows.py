# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestKnowledgeWorkflows(TransactionCase):
    """Test Knowledge FTS ranking, templates, stages, copy, emoji split & version history."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Users = cls.env["res.users"].with_context(
            no_reset_password=True,
            knowledge_skip_onboarding_article=True,
        )
        cls.user_a = Users.create(
            {
                "name": "Dana Editor",
                "login": "dana_knowledge@example.com",
                "email": "dana_knowledge@example.com",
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
        cls.user_b = Users.create(
            {
                "name": "Evan Reader",
                "login": "evan_knowledge@example.com",
                "email": "evan_knowledge@example.com",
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

    def test_fts_three_tier_ranking_and_private_isolation(self):
        Article = self.env["knowledge.article"]
        a_both = Article.with_user(self.user_a).create(
            {
                "name": "Quantum Guide",
                "body": (
                    "<h1>Quantum Guide</h1>"
                    "<p>Deep dive into quantum architecture and reliability.</p>"
                ),
                "internal_permission": "write",
            }
        )
        a_title = Article.with_user(self.user_a).create(
            {
                "name": "Quantum Checklist",
                "body": "<h1>Checklist</h1><p>General deployment steps for production.</p>",
                "internal_permission": "write",
            }
        )
        a_body = Article.with_user(self.user_a).create(
            {
                "name": "Operations Manual",
                "body": "<h1>Operations</h1><p>Includes quantum failover procedures.</p>",
                "internal_permission": "write",
            }
        )
        a_private = Article.with_user(self.user_a).create(
            {
                "name": "Quantum Secret",
                "body": "<h1>Quantum Secret</h1><p>Only Dana should find this quantum note.</p>",
                "internal_permission": "none",
                "article_member_ids": [
                    (0, 0, {"partner_id": self.user_a.partner_id.id, "permission": "write"})
                ],
            }
        )

        # Flush so GIN index & SQL search see created rows
        self.env.flush_all()

        results_b = Article.with_user(self.user_b).get_user_sorted_articles("quantum", limit=10)
        ids_b = [r["id"] for r in results_b]
        self.assertNotIn(
            a_private.id, ids_b, "Other user's Private article must not leak in quick search"
        )
        self.assertEqual(ids_b[:3], [a_both.id, a_title.id, a_body.id])

    def test_templates_gallery_stages_copy_and_history(self):
        Article = self.env["knowledge.article"]
        gallery = Article.with_user(self.user_a).get_available_templates()
        self.assertTrue(gallery["categories"], "Built-in template categories must be present")
        first_tpl = gallery["categories"][0]["templates"][0]

        created_id = Article.with_user(self.user_a).create_article_from_template(first_tpl["id"])
        art = Article.with_user(self.user_a).browse(created_id)
        self.assertEqual(art.category, "private")
        self.assertEqual(art.origin_template_id.id, first_tpl["id"])

        # Default item stages
        stage_ids = art.create_default_item_stages()
        stages = self.env["knowledge.article.stage"].browse(stage_ids)
        self.assertEqual(stages.mapped("name"), ["New", "Ongoing", "Done"])
        self.assertEqual(stages.mapped("fold"), [False, False, True])

        # HTML version history via html.field.history.mixin
        art.write({"body": "<h1>Revision One</h1><p>Initial draft body.</p>"})
        art.write({"body": "<h1>Revision Two</h1><p>Updated second draft body.</p>"})
        meta = art.html_field_history_metadata
        self.assertTrue(
            meta and meta.get("body"), "Version history metadata must record body revisions"
        )

        # Leading emoji extraction (R7)
        emoji_art = Article.with_user(self.user_a).create(
            {"name": "\U0001f680 Launch Plan", "internal_permission": "write"}
        )
        self.assertEqual(emoji_art.icon, "\U0001f680")
        self.assertEqual(emoji_art.name, "Launch Plan")
        self.assertEqual(emoji_art.display_name, "\U0001f680 Launch Plan")

        # Copy rewrites embedded view active_id/default_parent_id & copies items
        item = Article.with_user(self.user_a).create(
            {"name": "Task Alpha", "parent_id": art.id, "is_article_item": True}
        )
        art.write(
            {
                "body": (
                    f'<h1>Roadmap</h1><div data-embedded="view" '
                    f'data-embedded-props=\'{{"viewProps":{{"context":{{"active_id":{art.id},"default_parent_id":{art.id}}}}}}}\'></div>'
                )
            }
        )
        copy_id = art.with_user(self.user_a).action_make_copy()
        copied = Article.with_user(self.user_a).browse(copy_id)
        self.assertIn(f'"active_id": {copied.id}', copied.body)
        self.assertEqual(len(copied.child_ids.filtered("is_article_item")), 1)
        self.assertTrue(item.exists())
