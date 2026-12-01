# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.tests.common import HttpCase, tagged


@tagged("post_install", "-at_install")
class TestHelpdeskPortal(HttpCase):
    def setUp(self):
        super().setUp()
        self.portal_partner = self.env["res.partner"].create(
            {
                "name": "Portal Client Test",
                "email": "portal.client.hd@example.com",
            }
        )
        self.portal_user = self.env["res.users"].create(
            {
                "name": "Portal Client Test",
                "login": "portal_client_hd_test",
                "password": "portal_client_hd_test",
                "partner_id": self.portal_partner.id,
                "group_ids": [Command.set([self.env.ref("base.group_portal").id])],
            }
        )
        self.team = self.env["helpdesk.team"].create(
            {
                "name": "Portal Desk",
                "privacy_visibility": "portal",
                "allow_portal_ticket_closing": True,
            }
        )
        self.stage_open = self.env["helpdesk.stage"].create(
            {
                "name": "Portal Open",
                "sequence": 1,
                "fold": False,
                "team_ids": [Command.set([self.team.id])],
            }
        )
        self.stage_closed = self.env["helpdesk.stage"].create(
            {
                "name": "Portal Solved",
                "sequence": 2,
                "fold": True,
                "team_ids": [Command.set([self.team.id])],
            }
        )
        self.team.stage_ids = [Command.set([self.stage_open.id, self.stage_closed.id])]
        self.ticket = self.env["helpdesk.ticket"].create(
            {
                "name": "Portal replacement inquiry",
                "team_id": self.team.id,
                "stage_id": self.stage_open.id,
                "partner_id": self.portal_partner.id,
                "description": "<p>Need spare gasket.</p>",
            }
        )

    def test_portal_list_detail_and_self_close(self):
        self.authenticate("portal_client_hd_test", "portal_client_hd_test")

        # Portal tickets list
        resp_list = self.url_open("/my/tickets")
        self.assertEqual(resp_list.status_code, 200)
        self.assertIn("Portal replacement inquiry", resp_list.text)

        # Portal ticket detail
        resp_detail = self.url_open(f"/my/ticket/{self.ticket.id}")
        self.assertEqual(resp_detail.status_code, 200)
        self.assertIn("Portal replacement inquiry", resp_detail.text)
        self.assertIn("Close Ticket", resp_detail.text)

        # Close ticket via POST with CSRF token
        csrf = self.csrf_token()
        resp_close = self.url_open(
            f"/my/ticket/close/{self.ticket.id}",
            data={"csrf_token": csrf},
            allow_redirects=True,
        )
        self.assertEqual(resp_close.status_code, 200)
        self.ticket.invalidate_recordset()
        self.assertEqual(self.ticket.stage_id, self.stage_closed)
        self.assertTrue(self.ticket.closed_by_partner)
