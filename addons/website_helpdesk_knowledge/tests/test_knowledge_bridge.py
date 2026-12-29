# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import Command
from odoo.exceptions import ValidationError
from odoo.fields import Domain
from odoo.tests.common import HttpCase, tagged

SEARCH_TOKEN = "Kbridge42"


@tagged("post_install", "-at_install")
class TestWebsiteHelpdeskKnowledge(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.site_main = cls.env["website"].search(
            [("company_id", "=", cls.env.company.id)], limit=1
        )
        if not cls.site_main:
            cls.site_main = cls.env["website"].create(
                {"name": "Main Site", "company_id": cls.env.company.id}
            )
        Article = cls.env["knowledge.article"]
        cls.root = Article.create(
            {
                "name": "Support Root Handbook",
                "body": "<p>Root overview for the help center.</p>",
                "website_published": True,
                "internal_permission": "write",
            }
        )
        cls.child = Article.create(
            {
                "name": "Gateway Reset Guide",
                "parent_id": cls.root.id,
                "body": f"<p>Step by step guidance {SEARCH_TOKEN} for gateway reset.</p>",
                "website_published": True,
                "internal_permission": "write",
            }
        )
        cls.draft = Article.create(
            {
                "name": "Draft Internal Runbook",
                "parent_id": cls.root.id,
                "body": f"<p>Internal draft {SEARCH_TOKEN} not for visitors.</p>",
                "website_published": False,
                "internal_permission": "write",
            }
        )
        cls.other_root = Article.create(
            {
                "name": "Other Team Root",
                "body": "<p>Other team documentation.</p>",
                "website_published": True,
                "internal_permission": "write",
            }
        )
        cls.other_child = Article.create(
            {
                "name": "Other Team Guide",
                "parent_id": cls.other_root.id,
                "body": f"<p>Other team guide {SEARCH_TOKEN}.</p>",
                "website_published": True,
                "internal_permission": "write",
            }
        )

    def _make_team(self, **overrides):
        vals = {
            "name": "Knowledge Bridge Desk",
            "privacy_visibility": "portal",
            "use_website_helpdesk_form": True,
            "use_website_helpdesk_knowledge": True,
            "website_article_id": self.root.id,
            "website_id": self.site_main.id,
            "is_published": True,
        }
        vals.update(overrides)
        return self.env["helpdesk.team"].create(vals)

    def test_01_root_article_guard_blocks_unpublish_archive_reparent_delete(self):
        team = self._make_team()
        self.assertEqual(team.website_article_id, self.root)
        with self.assertRaises(ValidationError):
            self.root.write({"website_published": False})
        with self.assertRaises(ValidationError):
            self.root.write({"is_published": False})
        with self.assertRaises(ValidationError):
            self.root.write({"active": False})
        with self.assertRaises(ValidationError):
            self.root.write({"parent_id": self.other_root.id})
        with self.assertRaises(ValidationError):
            self.root.unlink()
        # A non-root article is not protected by the team root guard.
        self.child.write({"website_published": False})
        self.assertFalse(self.child.website_published)
        self.child.write({"website_published": True})
        self.assertTrue(self.child.website_published)
        self.root.write({"name": "Support Root Handbook"})
        self.assertTrue(self.root.exists())

    def test_02_knowledge_home_route_redirects_and_guards(self):
        team = self._make_team()
        resp = self.url_open(f"{team.website_url}/knowledge/home", allow_redirects=False)
        self.assertEqual(resp.status_code, 302)
        self.assertIn(f"/knowledge/article/{self.root.id}", resp.headers.get("Location", ""))

        no_root_team = self._make_team(website_article_id=False)
        resp_no_root = self.url_open(
            f"{no_root_team.website_url}/knowledge/home", allow_redirects=False
        )
        self.assertEqual(resp_no_root.status_code, 302)
        self.assertTrue(resp_no_root.headers.get("Location", "").endswith("/knowledge/home"))

        disabled_team = self._make_team(use_website_helpdesk_knowledge=False)
        self.assertEqual(
            self.url_open(f"{disabled_team.website_url}/knowledge/home").status_code, 404
        )
        hidden_team = self._make_team(is_published=False)
        self.assertEqual(
            self.url_open(f"{hidden_team.website_url}/knowledge/home").status_code, 404
        )

    def test_03_landing_articles_card_and_team_scope(self):
        team = self._make_team()
        self.assertTrue(team.show_knowledge_base_article)
        self.assertIn("knowledge", team._helpcenter_filter_types())
        self.assertIn(self.root, team.website_latest_articles)
        self.assertIn(self.child, team.website_latest_articles)
        self.assertNotIn(self.draft, team.website_latest_articles)
        self.assertNotIn(self.other_root, team.website_latest_articles)
        self.assertNotIn(self.other_child, team.website_latest_articles)

        resp = self.url_open(team.get_knowledge_base_url())
        self.assertEqual(resp.status_code, 200)
        self.assertIn("Articles", resp.text)
        self.assertIn("Browse articles", resp.text)
        self.assertIn(f"{team.website_url}/knowledge/home", resp.text)
        self.assertIn("Support Root Handbook", resp.text)
        self.assertIn("Gateway Reset Guide", resp.text)
        self.assertNotIn("Draft Internal Runbook", resp.text)
        self.assertNotIn("Other Team Guide", resp.text)

        plain_team = self._make_team(use_website_helpdesk_knowledge=False)
        self.assertFalse(plain_team.show_knowledge_base_article)
        self.assertNotIn("knowledge", plain_team._helpcenter_filter_types())
        self.assertFalse(plain_team.website_latest_articles)

    def test_04_search_scoped_to_team_root_and_published_only(self):
        team = self._make_team()
        self.assertTrue(self.root.root_article_id == self.root)

        details = self.site_main._search_get_details("knowledge", "name asc", {"helpdesk": team.id})
        article_detail = [d for d in details if d["model"] == "knowledge.article"][0]
        found = self.env["knowledge.article"].search(Domain.AND(article_detail["base_domain"]))
        self.assertIn(self.root, found)
        self.assertIn(self.child, found)
        self.assertNotIn(self.draft, found)
        self.assertNotIn(self.other_root, found)
        self.assertNotIn(self.other_child, found)

        # Without a helpdesk option the public detail still hides unpublished
        # articles and template items, but is not restricted to one team root.
        unscoped = self.site_main._search_get_details("knowledge", "name asc", {})
        unscoped_detail = [d for d in unscoped if d["model"] == "knowledge.article"][0]
        unscoped_found = self.env["knowledge.article"].search(
            Domain.AND(unscoped_detail["base_domain"])
        )
        self.assertIn(self.child, unscoped_found)
        self.assertIn(self.other_child, unscoped_found)
        self.assertNotIn(self.draft, unscoped_found)

        # Public unified search through the Help Center scopes to the team root.
        resp = self.url_open(
            f"{team.get_knowledge_base_url()}?search={SEARCH_TOKEN}&type=knowledge"
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn("Gateway Reset Guide", resp.text)
        self.assertNotIn("Draft Internal Runbook", resp.text)
        self.assertNotIn("Other Team Guide", resp.text)

        # An unpublished article is not leaked through the public reader URL.
        draft_resp = self.url_open(f"/knowledge/article/{self.draft.id}", allow_redirects=False)
        self.assertEqual(draft_resp.status_code, 303)
        self.assertIn("/web/login", draft_resp.headers.get("Location", ""))
        published_resp = self.url_open(f"/knowledge/article/{self.root.id}")
        self.assertEqual(published_resp.status_code, 200)
        self.assertIn("Support Root Handbook", published_resp.text)

    def test_05_article_acl_public_and_portal_visibility(self):
        public_user = self.env.ref("base.public_user")
        portal_group = self.env.ref("base.group_portal")
        portal_user = self.env["res.users"].create(
            {
                "name": "Knowledge Portal Reader",
                "login": "knowledge_portal_reader",
                "password": "knowledge_portal_reader",
                "email": "knowledge.portal.reader@example.test",
                "group_ids": [Command.set([portal_group.id])],
            }
        )
        Article = self.env["knowledge.article"]
        # A second published article in another root is readable by visitors.
        for user in (public_user, portal_user):
            self.assertEqual(Article.with_user(user).browse(self.child.id).name, self.child.name)
            self.assertEqual(
                Article.with_user(user).browse(self.other_child.id).name, self.other_child.name
            )

        # A team without knowledge enabled hides the card and the filter type.
        disabled = self._make_team(use_website_helpdesk_knowledge=False)
        self.assertFalse(disabled.show_knowledge_base_article)
        self.assertNotIn("knowledge", disabled._helpcenter_filter_types())
        # A knowledge-enabled team with a published article shows it.
        enabled = self._make_team()
        self.assertTrue(enabled.show_knowledge_base_article)
        self.assertIn("knowledge", enabled._helpcenter_filter_types())
