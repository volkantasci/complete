# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import json

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests.common import HttpCase, tagged

SCOPED_BRIDGES = (
    "website_helpdesk",
    "website_helpdesk_forum",
    "website_helpdesk_knowledge",
    "website_helpdesk_livechat",
    "website_helpdesk_slides",
    "website_helpdesk_slides_forum",
    "website_knowledge",
    "website_documents",
    "website_studio",
)


@tagged("post_install", "-at_install")
class TestWebsiteHelpdeskBundle(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_main = cls.env.company
        cls.company_alt = cls.env["res.company"].create({"name": "North Branch Co"})
        cls.site_main = cls.env["website"].search(
            [("company_id", "=", cls.company_main.id)], limit=1
        )
        if not cls.site_main:
            cls.site_main = cls.env["website"].create(
                {"name": "Main Site", "company_id": cls.company_main.id}
            )
        cls.site_alt = cls.env["website"].create(
            {
                "name": "North Site",
                "company_id": cls.company_alt.id,
                "domain": "https://north.example.test",
            }
        )

    def test_01_auto_install_and_deferred_boundary(self):
        installed = set(
            self.env["ir.module.module"]
            .search([("name", "in", list(SCOPED_BRIDGES)), ("state", "=", "installed")])
            .mapped("name")
        )
        self.assertEqual(installed, set(SCOPED_BRIDGES))
        # Wave E5a closed the E1a deferral: the bridge auto-installs once both
        # of its parents are installed in the current suite.
        installed_names = set(
            self.env["ir.module.module"]
            .search([("state", "=", "installed")])
            .mapped("name")
        )
        if {"helpdesk_sale_loyalty", "website_sale_loyalty"} <= installed_names:
            self.assertIn("website_helpdesk_sale_loyalty", installed_names)

    def test_02_team_form_cloning_and_menu_lifecycle(self):
        existing = self.env["helpdesk.team"].search([("use_website_helpdesk_form", "=", True)])
        existing.write({"use_website_helpdesk_form": False})
        team_a = self.env["helpdesk.team"].create(
            {
                "name": "Alpha Desk",
                "privacy_visibility": "portal",
                "use_website_helpdesk_form": True,
                "website_id": self.site_main.id,
            }
        )
        team_b = self.env["helpdesk.team"].create(
            {
                "name": "Beta Desk",
                "privacy_visibility": "portal",
                "use_website_helpdesk_form": True,
                "website_id": self.site_main.id,
            }
        )
        self.assertTrue(team_a.website_form_view_id)
        self.assertTrue(team_b.website_form_view_id)
        self.assertNotEqual(team_a.website_form_view_id, team_b.website_form_view_id)
        self.assertEqual(team_a.website_menu_id, team_b.website_menu_id)
        shared_menu_id = team_a.website_menu_id.id
        self.assertTrue(shared_menu_id)

        team_a.write({"is_published": True})
        team_a.write({"active": False})
        self.assertFalse(team_a.is_published)
        self.assertTrue(self.env["website.menu"].browse(shared_menu_id).exists())

        team_b.write({"use_website_helpdesk_form": False})
        self.assertFalse(self.env["website.menu"].browse(shared_menu_id).exists())

    def test_03_team_company_consistency_and_visibility(self):
        with self.assertRaises(ValidationError):
            self.env["helpdesk.team"].create(
                {
                    "name": "Mismatch Desk",
                    "company_id": self.company_main.id,
                    "privacy_visibility": "portal",
                    "use_website_helpdesk_form": True,
                    "website_id": self.site_alt.id,
                }
            )
        pub_team = self.env["helpdesk.team"].create(
            {
                "name": "Public Support Desk",
                "privacy_visibility": "portal",
                "use_website_helpdesk_form": True,
                "website_id": self.site_main.id,
                "is_published": True,
            }
        )
        draft_team = self.env["helpdesk.team"].create(
            {
                "name": "Hidden Support Desk",
                "privacy_visibility": "portal",
                "use_website_helpdesk_form": True,
                "website_id": self.site_main.id,
                "is_published": False,
            }
        )
        resp_draft = self.url_open(draft_team.website_url)
        self.assertEqual(resp_draft.status_code, 404)
        resp_pub = self.url_open(pub_team.website_url)
        self.assertEqual(resp_pub.status_code, 200)

    def test_04_public_ticket_submission_and_thank_you(self):
        team = self.env["helpdesk.team"].create(
            {
                "name": "Intake Desk",
                "privacy_visibility": "portal",
                "use_website_helpdesk_form": True,
                "website_id": self.site_main.id,
                "is_published": True,
            }
        )
        existing_partner = self.env["res.partner"].create(
            {
                "name": "Existing Caller",
                "email": "caller@example.test",
                "phone": "+15550001111",
            }
        )
        form_page = self.url_open(team.website_url)
        self.assertEqual(form_page.status_code, 200)
        resp = self.url_open(
            "/website/form/helpdesk.ticket",
            data={
                "team_id": team.id,
                "partner_name": "Existing Caller",
                "partner_email": "caller@example.test",
                "partner_phone": "+15559998888",
                "partner_company_name": "Caller LLC",
                "name": "Printer jam on floor two",
                "description": "Tray sensor stays lit after clearing paper.",
                "Serial Number": "SN-44810",
            },
            files={"attachment": ("note.txt", b"diagnostic log content", "text/plain")},
        )
        self.assertEqual(resp.status_code, 200)
        payload = json.loads(resp.text)
        ticket = self.env["helpdesk.ticket"].browse(payload["id"]).exists()
        self.assertTrue(ticket)
        self.assertEqual(ticket.team_id, team)
        self.assertEqual(ticket.partner_id, existing_partner)
        self.assertEqual(existing_partner.phone, "+15550001111")
        self.assertIn("SN-44810", ticket.description or "")
        thanks = self.url_open("/your-ticket-has-been-submitted")
        self.assertEqual(thanks.status_code, 200)
        self.assertIn("no-store", thanks.headers.get("Cache-Control", ""))

    def test_05_forum_knowledge_slides_bridges(self):
        root_art = self.env["knowledge.article"].create(
            {
                "name": "Support Root Handbook",
                "body": "<p>Restart instructions for gateway nodes.</p>",
                "website_published": True,
                "internal_permission": "write",
            }
        )
        forum = self.env["forum.forum"].create({"name": "Hardware Q&A"})
        ftag = self.env["forum.tag"].create({"name": "firmware", "forum_id": forum.id})
        course_one = self.env["slide.channel"].create(
            {"name": "Gateway Basics", "is_published": True, "visibility": "public"}
        )
        course_two = self.env["slide.channel"].create(
            {"name": "Gateway Diagnostics", "is_published": True, "visibility": "public"}
        )
        team = self.env["helpdesk.team"].create(
            {
                "name": "Center Desk",
                "privacy_visibility": "portal",
                "use_website_helpdesk_form": True,
                "use_website_helpdesk_knowledge": True,
                "use_website_helpdesk_forum": True,
                "use_website_helpdesk_slides": True,
                "website_article_id": root_art.id,
                "website_forum_ids": [(6, 0, forum.ids)],
                "website_slide_channel_ids": [(6, 0, [course_one.id, course_two.id])],
                "website_id": self.site_main.id,
                "is_published": True,
            }
        )
        self.assertTrue(team.show_knowledge_base)

        # Protected Knowledge root checks (R4)
        with self.assertRaises(ValidationError):
            root_art.write({"website_published": False})
        with self.assertRaises(ValidationError):
            root_art.write({"active": False})
        outer = self.env["knowledge.article"].create(
            {"name": "Outer Node", "website_published": True}
        )
        with self.assertRaises(ValidationError):
            root_art.write({"parent_id": outer.id})

        # Share on Forum wizard & guard (A8)
        htag = self.env["helpdesk.tag"].create({"name": "Firmware"})
        ticket = self.env["helpdesk.ticket"].create(
            {
                "name": "LED blinks amber",
                "description": "<p>Steady amber indicator after update.</p>",
                "team_id": team.id,
                "tag_ids": [(6, 0, htag.ids)],
            }
        )
        wiz = (
            self.env["helpdesk.ticket.select.forum.wizard"]
            .with_context(active_id=ticket.id)
            .create(
                {
                    "ticket_id": ticket.id,
                    "forum_id": forum.id,
                    "answer_content": "Hold reset 5s.",
                }
            )
        )
        self.assertIn(ftag, wiz.tag_ids)
        wiz.action_create_view_post()
        self.assertEqual(ticket.forum_post_count, 1)

        plain_team = self.env["helpdesk.team"].create({"name": "No Forum Desk"})
        plain_ticket = self.env["helpdesk.ticket"].create(
            {"name": "Plain", "team_id": plain_team.id}
        )
        with self.assertRaises(UserError):
            plain_ticket.action_share_ticket_on_forum()

        # eLearning multi-course catalog (A15)
        courses_resp = self.url_open(f"{team.website_url}/slides")
        self.assertEqual(courses_resp.status_code, 200)
        self.assertIn("Gateway Basics", courses_resp.text)

    def test_06_livechat_channel_group_and_chatbot_order(self):
        all_lc = self.env["helpdesk.team"].search([("use_website_helpdesk_livechat", "=", True)])
        all_lc.write({"use_website_helpdesk_livechat": False})
        lc_group = self.env.ref("website_helpdesk_livechat.group_use_website_helpdesk_livechat")
        helpdesk_user_group = self.env.ref("helpdesk.group_helpdesk_user")

        team = self.env["helpdesk.team"].create(
            {
                "name": "Chat Support Desk",
                "use_website_helpdesk_livechat": True,
            }
        )
        lc_chan = self.env["im_livechat.channel"].search([("name", "=", team.name)], limit=1)
        self.assertTrue(lc_chan)
        self.assertIn(lc_group, helpdesk_user_group.implied_ids)

        # Chatbot Create Ticket must follow Question Email (R9 / A14)
        script = self.env["chatbot.script"].create({"title": "Order Guard Bot"})
        with self.assertRaises(ValidationError):
            self.env["chatbot.script.step"].create(
                {
                    "chatbot_script_id": script.id,
                    "step_type": "create_ticket",
                    "message": "Filing ticket now",
                    "helpdesk_team_id": team.id,
                    "sequence": 1,
                }
            )

        # Origin channel access guard for ticket write (R8)
        private_chan = (
            self.env["discuss.channel"]
            .sudo()
            .create({"name": "Restricted Room", "channel_type": "group"})
        )
        basic_user = self.env["res.users"].create(
            {
                "name": "Agent Limited",
                "login": "agent_limited_e1a",
                "email": "agent_limited_e1a@example.test",
                "group_ids": [(6, 0, [helpdesk_user_group.id])],
            }
        )
        with self.assertRaises(AccessError):
            self.env["helpdesk.ticket"].with_user(basic_user).create(
                {
                    "name": "Unauthorized Link",
                    "team_id": team.id,
                    "origin_channel_id": private_chan.id,
                }
            )

        team.write({"use_website_helpdesk_livechat": False})
        self.assertNotIn(lc_group, helpdesk_user_group.implied_ids)
