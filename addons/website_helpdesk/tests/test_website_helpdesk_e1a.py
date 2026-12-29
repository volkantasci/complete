# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import json
import re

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

    def test_07_install_hook_company_team_and_ticket_form_guards(self):
        """R32 company-scoped hook ordering and R33 email/visitor-field guards."""
        Team = self.env["helpdesk.team"]
        Team.search([("use_website_helpdesk_form", "=", True)]).write(
            {"use_website_helpdesk_form": False, "is_published": False}
        )
        # Disable any pre-existing portal team so the hook selection is observable.
        Team.search(
            [
                ("company_id", "=", self.company_main.id),
                ("privacy_visibility", "=", "portal"),
            ]
        ).write({"active": False})
        alt_site_team = Team.create(
            {
                "name": "AAA Alt Company Desk",
                "company_id": self.company_alt.id,
                "privacy_visibility": "portal",
                "sequence": 1,
            }
        )
        main_b = Team.create(
            {
                "name": "Beta Main Desk",
                "company_id": self.company_main.id,
                "privacy_visibility": "portal",
                "sequence": 5,
            }
        )
        main_a = Team.create(
            {
                "name": "Alpha Main Desk",
                "company_id": self.company_main.id,
                "privacy_visibility": "portal",
                "sequence": 5,
            }
        )
        from odoo.addons.website_helpdesk import _configure_teams

        _configure_teams(self.env)
        main_a.invalidate_recordset(["use_website_helpdesk_form", "is_published"])
        main_b.invalidate_recordset(["use_website_helpdesk_form", "is_published"])
        alt_site_team.invalidate_recordset(["use_website_helpdesk_form", "is_published"])
        self.assertTrue(main_a.use_website_helpdesk_form)
        self.assertTrue(main_a.is_published)
        self.assertFalse(main_b.use_website_helpdesk_form)
        self.assertFalse(alt_site_team.use_website_helpdesk_form)

        # R33: invalid email is rejected with a validation error message, no ticket/partner.
        team = self.env["helpdesk.team"].create(
            {
                "name": "Guarded Intake Desk",
                "privacy_visibility": "portal",
                "use_website_helpdesk_form": True,
                "website_id": self.site_main.id,
                "is_published": True,
            }
        )
        tickets_before = self.env["helpdesk.ticket"].search_count([])
        partners_before = self.env["res.partner"].search_count([])
        bad_resp = self.url_open(
            "/website/form/helpdesk.ticket",
            data={
                "team_id": team.id,
                "partner_name": "Bad Email Visitor",
                "partner_email": "not-an-email",
                "name": "Invalid Email Ticket",
                "description": "Should not be created.",
            },
        )
        self.assertEqual(bad_resp.status_code, 200)
        bad_payload = json.loads(bad_resp.text)
        self.assertIn("error", bad_payload)
        self.assertIn("valid email", bad_payload["error"].lower())
        self.assertEqual(self.env["helpdesk.ticket"].search_count([]), tickets_before)
        self.assertEqual(self.env["res.partner"].search_count([]), partners_before)

        # Valid email is strictly normalised (case + surrounding spaces).
        existing = self.env["res.partner"].create(
            {
                "name": "Neutral Contact",
                "email": "visitor.norm@example.test",
                "phone": "",
            }
        )
        norm_resp = self.url_open(
            "/website/form/helpdesk.ticket",
            data={
                "team_id": team.id,
                "partner_name": "Neutral Contact",
                "partner_email": "  Visitor.Norm@Example.TEST ",
                "partner_phone": "+15557778888",
                "partner_company_name": "Injected LLC",
                "name": "Normalised Visitor Ticket",
                "description": "Visitor tries to alter the contact.",
            },
        )
        self.assertEqual(norm_resp.status_code, 200)
        norm_payload = json.loads(norm_resp.text)
        ticket = self.env["helpdesk.ticket"].browse(norm_payload["id"]).exists()
        self.assertTrue(ticket)
        self.assertEqual(ticket.partner_id, existing)
        existing.invalidate_recordset(["phone", "parent_name", "email"])
        self.assertEqual(existing.phone, "")
        self.assertEqual(existing.parent_name or "", "")

        # Existing partner with email is not modified by visitor phone/company-name,
        # even when the visitor supplies no phone value at all.
        existing.write({"phone": "+15551112222"})
        second_resp = self.url_open(
            "/website/form/helpdesk.ticket",
            data={
                "team_id": team.id,
                "partner_name": "Neutral Contact",
                "partner_email": "visitor.norm@example.test",
                "partner_company_name": "Overwrite LLC",
                "name": "Second Visitor Ticket",
                "description": "No phone supplied.",
            },
        )
        self.assertEqual(second_resp.status_code, 200)
        second_ticket = self.env["helpdesk.ticket"].browse(
            json.loads(second_resp.text)["id"]
        ).exists()
        self.assertTrue(second_ticket)
        existing.invalidate_recordset(["phone", "parent_name"])
        self.assertEqual(existing.phone, "+15551112222")
        self.assertEqual(existing.parent_name or "", "")

        # Internal users keep the baseline values (phone inverse still applies).
        internal_email = "internal.form@example.test"
        self.env["res.partner"].create(
            {"name": "Internal Contact", "email": internal_email, "phone": "+15550000000"}
        )
        internal_user = self.env["res.users"].create(
            {
                "name": "Internal Form User",
                "login": "internal_form_user_e1a",
                "password": "internal_form_user_e1a",
                "email": internal_email,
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
        internal_user.partner_id.write({"email": internal_email, "phone": "+15550000000"})
        self.authenticate("internal_form_user_e1a", "internal_form_user_e1a")
        form_page = self.url_open(team.website_url)
        self.assertEqual(form_page.status_code, 200)
        csrf_match = re.search(
            r'name="csrf_token"[^>]*value="([^"]+)"', form_page.text
        )
        self.assertTrue(csrf_match, "Ticket form should expose a CSRF token")
        internal_resp = self.url_open(
            "/website/form/helpdesk.ticket",
            data={
                "csrf_token": csrf_match.group(1),
                "team_id": team.id,
                "partner_name": "Internal Contact",
                "partner_email": internal_email,
                "partner_phone": "+15553334444",
                "partner_company_name": "Internal LLC",
                "name": "Internal Ticket",
                "description": "Internal user submits with phone.",
            },
        )
        self.assertEqual(internal_resp.status_code, 200)
        internal_ticket = self.env["helpdesk.ticket"].browse(
            json.loads(internal_resp.text)["id"]
        ).exists()
        self.assertTrue(internal_ticket)
        if internal_ticket.partner_id == internal_user.partner_id:
            internal_user.partner_id.invalidate_recordset(["phone"])
            self.assertEqual(internal_user.partner_id.phone, "+15553334444")
        else:
            self.fail("Internal user's own partner should resolve by matching email")
