# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests.common import HttpCase, tagged

FORUM_KARMA = {
    "karma_ask": 0,
    "karma_answer": 0,
    "karma_post": 0,
    "karma_close_own": 0,
    "karma_close_all": 0,
    "karma_edit_own": 0,
    "karma_edit_all": 0,
    "karma_unlink_own": 0,
    "karma_unlink_all": 0,
}


@tagged("post_install", "-at_install")
class TestWebsiteHelpdeskForum(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_main = cls.env.company
        cls.site_main = cls.env["website"].search(
            [("company_id", "=", cls.company_main.id)], limit=1
        )
        if not cls.site_main:
            cls.site_main = cls.env["website"].create(
                {"name": "Main Site", "company_id": cls.company_main.id}
            )
        cls.forum_one = cls.env["forum.forum"].create(
            {"name": "Forum One Bridge", "website_id": cls.site_main.id, **FORUM_KARMA}
        )
        cls.forum_two = cls.env["forum.forum"].create(
            {"name": "Forum Two Bridge", "website_id": cls.site_main.id, **FORUM_KARMA}
        )
        cls.forum_shared = cls.env["forum.forum"].create(
            {"name": "Forum Shared Bridge", "website_id": False, **FORUM_KARMA}
        )

    def _make_team(self, **overrides):
        vals = {
            "name": "Forum Bridge Desk",
            "privacy_visibility": "portal",
            "use_website_helpdesk_form": True,
            "use_website_helpdesk_forum": True,
            "website_forum_ids": [Command.set([self.forum_one.id, self.forum_two.id])],
            "website_id": self.site_main.id,
            "is_published": True,
        }
        vals.update(overrides)
        return self.env["helpdesk.team"].create(vals)

    def _make_question(self, forum, name="How do I reset the gateway?", **extra):
        vals = {
            "forum_id": forum.id,
            "name": name,
            "content": "<p>Need help with the gateway reset.</p>",
            "state": "active",
        }
        vals.update(extra)
        return self.env["forum.post"].create(vals)

    def test_01_help_center_community_card_and_top_posts(self):
        team = self._make_team()
        self.assertTrue(team.show_knowledge_base_forum)
        self.assertIn("forum_posts_only", team._helpcenter_filter_types())
        question = self._make_question(self.forum_one, "Amber LED after update")
        answer = self.env["forum.post"].create(
            {
                "forum_id": self.forum_one.id,
                "parent_id": question.id,
                "name": "Re: Amber LED",
                "content": "<p>Hold reset for 5 seconds.</p>",
                "state": "active",
            }
        )
        self.assertIn(question, team.top_forum_posts)
        self.assertNotIn(answer, team.top_forum_posts)

        resp = self.url_open(team.get_knowledge_base_url())
        self.assertEqual(resp.status_code, 200)
        self.assertIn("o_wh_kb_card", resp.text)
        self.assertIn("Community", resp.text)
        self.assertIn("Amber LED after update", resp.text)
        self.assertIn(f"{team.website_url}/forums", resp.text)
        # The forum card is ready: its CTA points at the team's forums directory
        # and the search result layout path is covered by test_08.

    def test_02_multi_forum_directory_and_redirects(self):
        team = self._make_team()
        resp = self.url_open(f"{team.website_url}/forums")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("Forum One Bridge", resp.text)
        self.assertIn("Forum Two Bridge", resp.text)
        self.assertNotIn("Forum Shared Bridge", resp.text)

        team.write({"website_forum_ids": [Command.set([self.forum_one.id])]})
        single = self.url_open(f"{team.website_url}/forums", allow_redirects=False)
        self.assertEqual(single.status_code, 302)
        self.assertIn("/forum/", single.headers.get("Location", ""))

        # Shared (website-less) forum is matched by the current website.
        team.write({"website_forum_ids": [Command.set([self.forum_shared.id])]})
        shared = self.url_open(f"{team.website_url}/forums", allow_redirects=False)
        self.assertEqual(shared.status_code, 302)
        self.assertIn("/forum/", shared.headers.get("Location", ""))

        team.write({"website_forum_ids": [Command.clear()]})
        none_linked = self.url_open(f"{team.website_url}/forums", allow_redirects=False)
        self.assertEqual(none_linked.status_code, 302)
        self.assertTrue(none_linked.headers.get("Location", "").endswith("/forum"))

    def test_03_visibility_public_vs_portal(self):
        portal_group = self.env.ref("base.group_portal")
        portal_user = self.env["res.users"].create(
            {
                "name": "Forum Portal Viewer",
                "login": "forum_portal_viewer",
                "password": "forum_portal_viewer",
                "email": "forum.portal.viewer@example.test",
                "group_ids": [Command.set([portal_group.id])],
            }
        )
        team = self._make_team()
        self.assertEqual(self.url_open(f"{team.website_url}/forums").status_code, 200)
        self.authenticate(portal_user.login, portal_user.password)
        self.assertEqual(self.url_open(f"{team.website_url}/forums").status_code, 200)
        self.logout()

        hidden = self._make_team(is_published=False)
        self.assertEqual(self.url_open(f"{hidden.website_url}/forums").status_code, 404)
        disabled = self._make_team(use_website_helpdesk_forum=False)
        self.assertEqual(self.url_open(f"{disabled.website_url}/forums").status_code, 404)

    def test_04_share_on_forum_wizard_with_accepted_answer(self):
        team = self._make_team()
        htag = self.env["helpdesk.tag"].create({"name": "Gateway"})
        ftag = self.env["forum.tag"].create({"name": "Gateway", "forum_id": self.forum_one.id})
        ticket = self.env["helpdesk.ticket"].create(
            {
                "name": "Ticket to share",
                "description": "<p>Write the ticket body here.</p>",
                "team_id": team.id,
                "tag_ids": [Command.set(htag.ids)],
            }
        )
        self.assertTrue(ticket.can_share_forum)
        action = ticket.action_share_ticket_on_forum()
        self.assertEqual(action["res_model"], "helpdesk.ticket.select.forum.wizard")
        self.assertEqual(action["context"]["active_ticket_id"], ticket.id)
        self.assertEqual(action["target"], "new")

        wizard = (
            self.env["helpdesk.ticket.select.forum.wizard"]
            .with_context(active_ticket_id=ticket.id)
            .create({})
        )
        self.assertEqual(wizard.ticket_id, ticket)
        self.assertEqual(wizard.forum_id, self.forum_one)
        self.assertEqual(wizard.title, ticket.name)
        self.assertEqual(wizard.tag_ids, ftag)

        wizard.write(
            {
                "title": "Gateway reset question",
                "description": "<p>Formatted content</p>",
                "answer_content": "<p>Hold reset for 5 seconds.</p>",
            }
        )
        result = wizard.action_create_view_post()
        self.assertEqual(result["type"], "ir.actions.act_url")
        self.assertIn("/forum/", result["url"])

        question = self.env["forum.post"].search(
            [
                ("forum_id", "=", self.forum_one.id),
                ("parent_id", "=", False),
                ("ticket_id", "=", ticket.id),
            ],
            limit=1,
        )
        self.assertTrue(question)
        self.assertEqual(question.name, "Gateway reset question")
        self.assertIn(ftag, question.tag_ids)
        answers = self.env["forum.post"].search([("parent_id", "=", question.id)])
        self.assertEqual(len(answers), 1)
        self.assertTrue(answers.is_correct)
        self.assertTrue(question.has_validated_answer)
        self.assertIn(question, ticket.forum_post_ids)
        self.assertEqual(ticket.forum_post_count, 1)
        self.assertEqual(question.ticket_id, ticket)

    def test_05_share_on_forum_wizard_without_answer(self):
        team = self._make_team()
        ticket = self.env["helpdesk.ticket"].create({"name": "Plain share", "team_id": team.id})
        wizard = (
            self.env["helpdesk.ticket.select.forum.wizard"]
            .with_context(active_ticket_id=ticket.id)
            .create({"title": "Plain share", "forum_id": self.forum_one.id})
        )
        action = wizard.action_create_post()
        self.assertEqual(action["type"], "ir.actions.act_window_close")
        post = self.env["forum.post"].search(
            [
                ("forum_id", "=", self.forum_one.id),
                ("parent_id", "=", False),
                ("ticket_id", "=", ticket.id),
            ],
            limit=1,
        )
        self.assertTrue(post)
        self.assertFalse(post.has_validated_answer)
        self.assertEqual(self.env["forum.post"].search_count([("parent_id", "=", post.id)]), 0)
        self.assertIn(post, ticket.forum_post_ids)
        self.assertEqual(ticket.forum_post_count, 1)

    def test_06_share_guard_requires_forum_channel(self):
        plain_team = self.env["helpdesk.team"].create(
            {"name": "No Forum Channel Desk", "privacy_visibility": "portal"}
        )
        ticket = self.env["helpdesk.ticket"].create({"name": "No forum", "team_id": plain_team.id})
        self.assertFalse(ticket.can_share_forum)
        with self.assertRaises(UserError):
            ticket.action_share_ticket_on_forum()

    def test_07_question_menu_and_forum_data_endpoint(self):
        team = self._make_team()
        question = self._make_question(self.forum_two, "Public question for agents")
        agent = self.env["res.users"].create(
            {
                "name": "Forum Agent",
                "login": "forum_agent_bridge",
                "password": "forum_agent_bridge",
                "email": "forum.agent.bridge@example.test",
                "group_ids": [
                    Command.set(
                        [
                            self.env.ref("base.group_user").id,
                            self.env.ref("helpdesk.group_helpdesk_user").id,
                        ]
                    )
                ],
            }
        )
        team.write({"member_ids": [Command.link(agent.id)]})
        question.write({"state": "active"})
        slug = self.env["ir.http"]._slug
        question_url = f"/forum/{slug(self.forum_two)}/{slug(question)}"

        # Public anonymous visitors get no Helpdesk action in the question menu.
        anon = self.url_open(question_url)
        self.assertEqual(anon.status_code, 200)
        self.assertNotIn("Create Ticket", anon.text)

        self.authenticate(agent.login, agent.password)
        page = self.url_open(question_url)
        self.assertEqual(page.status_code, 200)
        self.assertIn("create_ticket_forum", page.text)
        self.assertIn("Create Ticket", page.text)
        fetch_path = f"/forum/{slug(self.forum_two)}/{slug(question)}/get-forum-data"
        self.assertIn(fetch_path, page.text)

        data = self.make_jsonrpc_request(fetch_path)
        self.assertEqual(data["title"], "Public question for agents")
        self.assertIn("gateway reset", data["content"])
        self.assertIn(team.id, [item["id"] for item in data["teams"]])
        self.assertEqual(data["partner_name"], question.create_uid.partner_id.name)

        created = self.env["forum.forum"].create_ticket(
            question.id,
            {"name": "Escalated from forum", "team_id": team.id, "description": "Body"},
        )
        ticket = self.env["helpdesk.ticket"].browse(created["ticket_id"])
        self.assertTrue(ticket.exists())
        self.assertEqual(ticket.team_id, team)
        self.assertEqual(ticket.name, "Escalated from forum")
        self.assertEqual(ticket.forum_post_ids, question)
        self.assertEqual(question.ticket_id, ticket)
        self.assertTrue(
            any("Escalated from forum discussion" in (m.body or "") for m in ticket.message_ids)
        )

        # Once linked, the question menu offers "View Ticket" instead of "Create Ticket".
        linked_page = self.url_open(question_url)
        self.assertEqual(linked_page.status_code, 200)
        self.assertIn("View Ticket", linked_page.text)
        self.assertIn(f"/odoo/all-tickets/{ticket.id}", linked_page.text)
        self.assertNotIn("create_ticket_forum", linked_page.text)

        with self.assertRaises(UserError):
            self.env["forum.forum"].create_ticket(question.id, {"team_id": 99999999})
        with self.assertRaises(UserError):
            self.env["forum.forum"].create_ticket(99999999, {"team_id": team.id})

    def test_08_unified_forum_search_scoping_and_result_row(self):
        team = self._make_team()
        tag = self.env["forum.tag"].create({"name": "Zebratag", "forum_id": self.forum_one.id})
        question = self._make_question(
            self.forum_one,
            "Zebraforumtoken question",
            tag_ids=[Command.set(tag.ids)],
        )
        other = self._make_question(self.forum_shared, "Zebraforumtoken other")
        self.assertTrue(question and other)

        details = self.site_main._search_get_details(
            "forum_posts_only", "name asc", {"helpdesk": team.id, "tag": ""}
        )
        post_detail = [d for d in details if d["model"] == "forum.post"][0]
        found = self.env["forum.post"].search(post_detail["base_domain"])
        self.assertIn(question, found)
        self.assertNotIn(other, found)

        resp = self.url_open(
            f"{team.get_knowledge_base_url()}?search=Zebraforumtoken&type=forum_posts_only"
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn("Zebraforumtoken question", resp.text)
        self.assertNotIn("Zebraforumtoken other", resp.text)
        self.assertIn("Zebratag", resp.text)
        self.assertIn("Zebraforumtoken", resp.text)

    def test_09_forum_tags_and_filter_types_are_scoped(self):
        team = self._make_team()
        tag = self.env["forum.tag"].create({"name": "Tagbridge", "forum_id": self.forum_one.id})
        self._make_question(
            self.forum_one, "Tagged bridge question", tag_ids=[Command.set(tag.ids)]
        )
        tags = team._helpcenter_filter_tags()
        self.assertIn("tagbridge", tags)
        self.assertIn("tagbridge", team._helpcenter_filter_tags(search_type="forum_posts_only"))

        team.write({"use_website_helpdesk_forum": False})
        self.assertFalse(team.show_knowledge_base_forum)
        self.assertNotIn("forum_posts_only", team._helpcenter_filter_types())
        self.assertNotIn("tagbridge", team._helpcenter_filter_tags())
