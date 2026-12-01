# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestKnowledgeViewsAndMetadata(TransactionCase):
    """Verify XML views, window actions, menus, and QWeb email templates compile cleanly."""

    def test_all_knowledge_views_load_via_get_views(self):
        Article = self.env["knowledge.article"]
        form_view = self.env.ref("knowledge.knowledge_article_view_form")
        list_view = self.env.ref("knowledge.knowledge_article_view_tree")
        kanban_view = self.env.ref("knowledge.knowledge_article_view_kanban")
        hierarchy_view = self.env.ref("knowledge.knowledge_article_view_hierarchy")
        trash_view = self.env.ref("knowledge.knowledge_article_view_tree_trash")
        item_cards = self.env.ref("knowledge.knowledge_article_item_view_kanban")
        item_stages = self.env.ref("knowledge.knowledge_article_item_view_kanban_stages")
        item_list = self.env.ref("knowledge.knowledge_article_item_view_list")
        item_cal = self.env.ref("knowledge.knowledge_article_item_view_calendar")
        search_view = self.env.ref("knowledge.knowledge_article_view_search")

        loaded = Article.get_views(
            [
                (form_view.id, "form"),
                (list_view.id, "list"),
                (kanban_view.id, "kanban"),
                (hierarchy_view.id, "hierarchy"),
                (search_view.id, "search"),
            ]
        )
        self.assertIn("form", loaded["views"])
        self.assertIn("list", loaded["views"])
        self.assertIn("kanban", loaded["views"])
        self.assertIn("hierarchy", loaded["views"])
        self.assertIn("last_edition_user_name", loaded["views"]["form"]["arch"])

        loaded_items = Article.get_views(
            [
                (trash_view.id, "list"),
                (item_cards.id, "kanban"),
                (item_cal.id, "calendar"),
            ]
        )
        self.assertIn("list", loaded_items["views"])
        self.assertIn("kanban", loaded_items["views"])
        self.assertIn("calendar", loaded_items["views"])

        loaded_stages = Article.get_views([(item_stages.id, "kanban"), (item_list.id, "list")])
        self.assertIn("default_group_by", loaded_stages["views"]["kanban"]["arch"])
        self.assertIn("sequence", loaded_stages["views"]["list"]["arch"])

    def test_menus_actions_and_qweb_email_templates_render(self):
        root_menu = self.env.ref("knowledge.knowledge_menu_root")
        self.assertEqual(root_menu.name, "Knowledge")
        self.assertTrue(self.env.ref("knowledge.knowledge_menu_home"))
        self.assertTrue(self.env.ref("knowledge.knowledge_menu_articles"))
        self.assertTrue(self.env.ref("knowledge.knowledge_article_action"))
        self.assertTrue(self.env.ref("knowledge.knowledge_article_action_trashed"))
        self.assertTrue(self.env.ref("knowledge.knowledge_article_action_form"))

        article = self.env["knowledge.article"].create(
            {"name": "Render Check", "internal_permission": "write"}
        )
        qweb = self.env["ir.qweb"]
        invite_html = qweb._render(
            "knowledge.knowledge_article_mail_invite",
            {
                "inviter": self.env.user,
                "article": article,
                "permission_label": "Can Edit",
                "extra_message": "Welcome aboard.",
                "access_url": f"http://localhost/knowledge/article/{article.id}",
            },
        )
        self.assertIn("Render Check", str(invite_html))
        self.assertIn("Can Edit", str(invite_html))

        trash_html = qweb._render(
            "knowledge.knowledge_article_trash_notification",
            {
                "actor": self.env.user,
                "articles": article,
                "limit_days": 30,
                "trash_url": "http://localhost/odoo/action-knowledge.knowledge_article_action_trashed",
            },
        )
        self.assertIn("Render Check", str(trash_html))
        self.assertIn("30", str(trash_html))

        onboard_html = qweb._render(
            "knowledge.knowledge_article_user_onboarding",
            {"article_title": "Welcome Tester"},
        )
        self.assertIn("Welcome Tester", str(onboard_html))
