# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import Command
from odoo.fields import Domain
from odoo.tests.common import HttpCase, tagged

SLIDE_TOKEN = "Sbridge42"


@tagged("post_install", "-at_install")
class TestWebsiteHelpdeskSlides(HttpCase):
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
        Channel = cls.env["slide.channel"]
        cls.course_public = Channel.create(
            {
                "name": "Gateway Basics",
                "is_published": True,
                "visibility": "public",
                "website_id": cls.site_main.id,
            }
        )
        cls.course_public_two = Channel.create(
            {
                "name": "Gateway Diagnostics",
                "is_published": True,
                "visibility": "public",
                "website_id": cls.site_main.id,
            }
        )
        cls.course_draft = Channel.create(
            {
                "name": "Secret Draft Course",
                "is_published": False,
                "visibility": "public",
                "website_id": cls.site_main.id,
            }
        )
        cls.course_connected = Channel.create(
            {
                "name": "Connected Members Course",
                "is_published": True,
                "visibility": "connected",
                "website_id": cls.site_main.id,
            }
        )
        cls.course_other = Channel.create(
            {
                "name": "Other Team Course",
                "is_published": True,
                "visibility": "public",
                "website_id": cls.site_main.id,
            }
        )
        Slide = cls.env["slide.slide"]
        cls.lesson_public = Slide.create(
            {
                "name": "Reset the Gateway",
                "channel_id": cls.course_public.id,
                "slide_category": "article",
                "is_published": True,
                "is_preview": True,
                "description": f"<p>Lesson body {SLIDE_TOKEN}.</p>",
            }
        )
        cls.lesson_draft = Slide.create(
            {
                "name": "Internal Draft Lesson",
                "channel_id": cls.course_public.id,
                "slide_category": "article",
                "is_published": False,
                "html_content": f"<p>Draft lesson {SLIDE_TOKEN}.</p>",
            }
        )
        cls.lesson_other = Slide.create(
            {
                "name": "Other Course Lesson",
                "channel_id": cls.course_other.id,
                "slide_category": "article",
                "is_published": True,
                "html_content": f"<p>Other lesson {SLIDE_TOKEN}.</p>",
            }
        )

    def _make_team(self, **overrides):
        vals = {
            "name": "Slides Bridge Desk",
            "privacy_visibility": "portal",
            "use_website_helpdesk_form": True,
            "use_website_helpdesk_slides": True,
            "website_slide_channel_ids": [
                Command.set(
                    [
                        self.course_public.id,
                        self.course_public_two.id,
                        self.course_draft.id,
                        self.course_connected.id,
                    ]
                )
            ],
            "website_id": self.site_main.id,
            "is_published": True,
        }
        vals.update(overrides)
        return self.env["helpdesk.team"].create(vals)

    def test_01_courses_card_shows_only_published_visitable_courses(self):
        team = self._make_team()
        self.assertTrue(team.show_knowledge_base_slide_channel)
        self.assertIn("slides", team._helpcenter_filter_types())
        top = team.website_top_channels
        self.assertIn(self.course_public, top)
        self.assertIn(self.course_public_two, top)
        self.assertNotIn(self.course_draft, top)
        self.assertNotIn(self.course_other, top)

        resp = self.url_open(team.get_knowledge_base_url())
        self.assertEqual(resp.status_code, 200)
        self.assertIn("Courses", resp.text)
        self.assertIn("Take courses", resp.text)
        self.assertIn(f"{team.website_url}/slides", resp.text)
        self.assertIn("Gateway Basics", resp.text)
        self.assertIn("Gateway Diagnostics", resp.text)
        self.assertNotIn("Secret Draft Course", resp.text)
        self.assertNotIn("Other Team Course", resp.text)

        plain = self._make_team(use_website_helpdesk_slides=False)
        self.assertFalse(plain.show_knowledge_base_slide_channel)
        self.assertNotIn("slides", plain._helpcenter_filter_types())
        self.assertFalse(plain.website_top_channels)

    def test_02_slides_catalog_route_single_and_multi_course(self):
        team = self._make_team()
        resp = self.url_open(f"{team.website_url}/slides")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("Gateway Basics", resp.text)
        self.assertIn("Gateway Diagnostics", resp.text)
        self.assertIn("Back to help", resp.text)
        self.assertNotIn("Secret Draft Course", resp.text)
        self.assertNotIn("Other Team Course", resp.text)

        # A team whose only linked courses are filtered out falls back to /slides.
        only_draft = self._make_team(
            website_slide_channel_ids=[Command.set([self.course_draft.id])]
        )
        fallback = self.url_open(f"{only_draft.website_url}/slides", allow_redirects=False)
        self.assertEqual(fallback.status_code, 302)
        self.assertTrue(fallback.headers.get("Location", "").endswith("/slides"))

        single = self._make_team(
            website_slide_channel_ids=[Command.set([self.course_public.id, self.course_draft.id])]
        )
        redirect = self.url_open(f"{single.website_url}/slides", allow_redirects=False)
        self.assertEqual(redirect.status_code, 302)
        self.assertIn("/slides/", redirect.headers.get("Location", ""))
        self.assertNotIn("secret-draft", redirect.headers.get("Location", "").lower())

        disabled = self._make_team(use_website_helpdesk_slides=False)
        self.assertEqual(self.url_open(f"{disabled.website_url}/slides").status_code, 404)
        hidden = self._make_team(is_published=False)
        self.assertEqual(self.url_open(f"{hidden.website_url}/slides").status_code, 404)

    def test_03_slide_and_channel_search_scoped_and_published_only(self):
        team = self._make_team()
        options = {"helpdesk": team.id, "tag": ""}
        details = self.site_main._search_get_details("slides", "name asc", options)
        channels = [d for d in details if d["model"] == "slide.channel"]
        slides = [d for d in details if d["model"] == "slide.slide"]
        self.assertTrue(channels and slides)

        found_channels = self.env["slide.channel"].search(Domain.AND(channels[0]["base_domain"]))
        self.assertIn(self.course_public, found_channels)
        self.assertNotIn(self.course_draft, found_channels)
        self.assertNotIn(self.course_other, found_channels)

        found_slides = self.env["slide.slide"].search(Domain.AND(slides[0]["base_domain"]))
        self.assertIn(self.lesson_public, found_slides)
        self.assertNotIn(self.lesson_draft, found_slides)
        self.assertNotIn(self.lesson_other, found_slides)

        # The unified Help Center search returns the scoped course and lesson,
        # never the unpublished lesson or the foreign course.
        resp = self.url_open(f"{team.get_knowledge_base_url()}?search={SLIDE_TOKEN}&type=slides")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("Reset the Gateway", resp.text)
        self.assertNotIn("Internal Draft Lesson", resp.text)
        self.assertNotIn("Other Course Lesson", resp.text)

        course_resp = self.url_open(f"{team.get_knowledge_base_url()}?search=Gateway&type=slides")
        self.assertEqual(course_resp.status_code, 200)
        self.assertIn("Gateway Basics", course_resp.text)
        self.assertNotIn("Other Team Course", course_resp.text)

        # Without a helpdesk option the core detail stays public.
        unscoped = self.site_main._search_get_details("slides", "name asc", {})
        self.assertTrue(any(d["model"] == "slide.channel" for d in unscoped))

    def test_04_public_vs_connected_course_visibility(self):
        team = self._make_team()
        public_user = self.env.ref("base.public_user")
        visible_paths = team.with_user(public_user)._visible_courses_domain()
        public_courses = self.env["slide.channel"].sudo().search(visible_paths)
        self.assertIn(self.course_public, public_courses)
        self.assertIn(self.course_public_two, public_courses)
        self.assertNotIn(self.course_connected, public_courses)
        self.assertNotIn(self.course_draft, public_courses)
        self.assertNotIn(self.course_other, public_courses)

        # Signed-in portal users also see connected courses.
        portal_group = self.env.ref("base.group_portal")
        portal_user = self.env["res.users"].create(
            {
                "name": "Slides Portal Viewer",
                "login": "slides_portal_viewer",
                "password": "slides_portal_viewer",
                "email": "slides.portal.viewer@example.test",
                "group_ids": [Command.set([portal_group.id])],
            }
        )
        signed_in_paths = team.with_user(portal_user)._visible_courses_domain()
        signed_in_courses = self.env["slide.channel"].sudo().search(signed_in_paths)
        self.assertIn(self.course_connected, signed_in_courses)
        self.assertNotIn(self.course_draft, signed_in_courses)

    def test_05_course_helpdesk_teams_link_and_smart_button(self):
        team = self._make_team()
        self.assertIn(team, self.course_public.helpdesk_team_ids)
        self.assertEqual(self.course_public.helpdesk_team_count, 1)

        single = self.course_public.action_view_helpdesk_teams()
        self.assertEqual(single["res_model"], "helpdesk.team")
        self.assertEqual(single["res_id"], team.id)
        self.assertEqual(single["view_mode"], "form")

        second = self._make_team(name="Second Slides Desk")
        self.assertIn(second, self.course_public.helpdesk_team_ids)
        self.course_public.invalidate_recordset(["helpdesk_team_count"])
        self.assertEqual(self.course_public.helpdesk_team_count, 2)
        multi = self.course_public.action_view_helpdesk_teams()
        self.assertEqual(multi["res_model"], "helpdesk.team")
        self.assertIn(team.id, multi["domain"][0][2])
        self.assertIn(second.id, multi["domain"][0][2])

        # Search options scoping follows team links
        detail = self.env["slide.channel"]._search_get_detail(
            self.site_main, "name asc", {"helpdesk": team.id}
        )
        scoped = self.env["slide.channel"].search(Domain.AND(detail["base_domain"]))
        self.assertIn(self.course_public, scoped)
        self.assertNotIn(self.course_other, scoped)
        lesson_detail = self.env["slide.slide"]._search_get_detail(
            self.site_main, "name asc", {"helpdesk": team.id}
        )
        scoped_lessons = self.env["slide.slide"].search(Domain.AND(lesson_detail["base_domain"]))
        self.assertIn(self.lesson_public, scoped_lessons)
        self.assertNotIn(self.lesson_other, scoped_lessons)
