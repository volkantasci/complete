# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import Command
from odoo.addons.website_helpdesk_forum.controllers.main import WebsiteForumHelpdesk
from odoo.addons.website_helpdesk_slides_forum.controllers.forum_slides_controller import (
    SUPPRESS_COURSES_KEY,
    ForumDirectorySlidesSuppressor,
)
from odoo.tests.common import HttpCase, tagged

COURSES_LINK = 'href="/slides"'


@tagged("post_install", "-at_install")
class TestWebsiteHelpdeskSlidesForum(HttpCase):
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
        cls.forum_plain_a = cls.env["forum.forum"].create(
            {"name": "Plain Support A", "website_id": cls.site_main.id}
        )
        cls.forum_plain_b = cls.env["forum.forum"].create(
            {"name": "Plain Support B", "website_id": cls.site_main.id}
        )
        cls.forum_course = cls.env["forum.forum"].create(
            {"name": "Helpdesk Course Discussion", "website_id": cls.site_main.id}
        )
        cls.course = cls.env["slide.channel"].create(
            {
                "name": "Helpdesk Course",
                "is_published": True,
                "visibility": "public",
                "website_id": cls.site_main.id,
                "forum_id": cls.forum_course.id,
            }
        )

    def _make_team(self, **overrides):
        vals = {
            "name": "Slides Forum Bridge Desk",
            "privacy_visibility": "portal",
            "use_website_helpdesk_form": True,
            "use_website_helpdesk_forum": True,
            "use_website_helpdesk_slides": True,
            "website_forum_ids": [
                Command.set(
                    [
                        self.forum_plain_a.id,
                        self.forum_plain_b.id,
                        self.forum_course.id,
                    ]
                )
            ],
            "website_slide_channel_ids": [Command.set([self.course.id])],
            "website_id": self.site_main.id,
            "is_published": True,
        }
        vals.update(overrides)
        return self.env["helpdesk.team"].create(vals)

    def test_01_multi_forum_directory_hides_duplicate_courses_link(self):
        team = self._make_team()
        resp = self.url_open(f"{team.website_url}/forums")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("Plain Support A", resp.text)
        self.assertIn("Plain Support B", resp.text)
        self.assertIn("Helpdesk Course Discussion", resp.text)
        # The redundant eLearning "Check out our courses" link is suppressed on
        # the Helpdesk multi-forum directory screen.
        self.assertNotIn("Check out our courses", resp.text)
        # The Course badge for the course-linked forum remains.
        self.assertIn("Course", resp.text)

    def test_02_controller_override_sets_suppression_flag(self):
        team = self._make_team()
        forums = team.website_forum_ids
        base_values = WebsiteForumHelpdesk()._get_helpdesk_forums_render_values(team, forums)
        self.assertNotIn(SUPPRESS_COURSES_KEY, base_values)
        self.assertEqual(base_values["forums"], forums)
        self.assertEqual(base_values["team"], team)
        self.assertEqual(base_values["main_object"], team)

        suppressed = ForumDirectorySlidesSuppressor()._get_helpdesk_forums_render_values(
            team, forums
        )
        self.assertTrue(suppressed[SUPPRESS_COURSES_KEY])
        self.assertEqual(suppressed["forums"], forums)
        self.assertEqual(suppressed["team"], team)
        self.assertEqual(suppressed["main_object"], team)

    def test_03_regular_website_forum_directory_keeps_courses_link(self):
        # Outside the Helpdesk directory (standard website forum index), the
        # eLearning directory button stays visible for course-linked forums.
        resp = self.url_open("/forum")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(self.forum_course.name, resp.text)
        self.assertIn(COURSES_LINK, resp.text)
        self.assertIn("Check out our courses", resp.text)

    def test_04_team_directory_redirect_and_visibility_guards(self):
        team = self._make_team()
        team.write({"website_forum_ids": [Command.set([self.forum_plain_a.id])]})
        single = self.url_open(f"{team.website_url}/forums", allow_redirects=False)
        self.assertEqual(single.status_code, 302)
        self.assertIn("/forum/", single.headers.get("Location", ""))

        hidden = self._make_team(is_published=False)
        self.assertEqual(self.url_open(f"{hidden.website_url}/forums").status_code, 404)
        disabled = self._make_team(use_website_helpdesk_forum=False)
        self.assertEqual(self.url_open(f"{disabled.website_url}/forums").status_code, 404)
