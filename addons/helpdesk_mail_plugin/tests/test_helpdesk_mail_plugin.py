# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64
import json
from contextlib import contextmanager
from datetime import timedelta
from unittest.mock import patch

from odoo import SUPERUSER_ID, Command, fields
from odoo.http import request
from odoo.tests.common import HttpCase, tagged


@contextmanager
def mock_outlook_auth(login):
    def patched_auth(*args, **kwargs):
        request.update_env(
            user=request.env["res.users"]
            .with_user(SUPERUSER_ID)
            .search([("login", "=", login)], limit=1)
        )

    with patch(
        "odoo.addons.mail_plugin.models.ir_http.IrHttp._auth_method_outlook",
        new=patched_auth,
    ):
        yield


@tagged("post_install", "-at_install")
class TestHelpdeskMailPlugin(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create(
            {"name": "Mail Plugin Customer", "email": "plugin_customer@example.com"}
        )
        cls.plugin_user = cls.env["res.users"].create(
            {
                "name": "Mail Plugin Agent",
                "login": "mail_plugin_agent_test",
                "email": "mail_plugin_agent@example.com",
                "group_ids": [
                    Command.set(
                        [
                            cls.env.ref("base.group_user").id,
                            cls.env.ref("base.group_partner_manager").id,
                            cls.env.ref("helpdesk.group_helpdesk_user").id,
                        ]
                    )
                ],
            }
        )
        cls.basic_user = cls.env["res.users"].create(
            {
                "name": "Mail Plugin Basic User",
                "login": "mail_plugin_basic_test",
                "email": "mail_plugin_basic@example.com",
                "group_ids": [
                    Command.set(
                        [
                            cls.env.ref("base.group_user").id,
                            cls.env.ref("base.group_partner_manager").id,
                        ]
                    )
                ],
            }
        )
        cls.team = cls.env["helpdesk.team"].create({"name": "Mail Plugin Team"})
        cls.stage = cls.env["helpdesk.stage"].create(
            {
                "name": "Mail Plugin New",
                "sequence": 1,
                "team_ids": [Command.set([cls.team.id])],
            }
        )
        cls.team.stage_ids = [Command.set([cls.stage.id])]
        now = fields.Datetime.now()
        cls.ticket_old = cls.env["helpdesk.ticket"].create(
            {
                "name": "Bridge privacy old ticket",
                "team_id": cls.team.id,
                "partner_id": cls.partner.id,
                "priority": "1",
                "close_date": now - timedelta(days=2),
            }
        )
        cls.ticket_new = cls.env["helpdesk.ticket"].create(
            {
                "name": "Bridge privacy new ticket",
                "team_id": cls.team.id,
                "partner_id": cls.partner.id,
                "priority": "3",
                "close_date": now,
            }
        )

    def _json_call(self, url, params):
        response = self.url_open(
            url,
            data=json.dumps(
                {"jsonrpc": "2.0", "method": "call", "params": params}
            ).encode(),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertNotIn("error", payload)
        return payload.get("result")

    def test_contact_payload_search_and_whitelists(self):
        with mock_outlook_auth("mail_plugin_agent_test"):
            result = self._json_call(
                "/mail_plugin/partner/get", {"partner_id": self.partner.id}
            )
            self.assertEqual(result["ticket_count"], 2)
            self.assertEqual(
                [ticket["id"] for ticket in result["tickets"]],
                [self.ticket_new.id, self.ticket_old.id],
            )
            self.assertEqual(result["tickets"][0]["name"], self.ticket_new.display_name)
            self.assertEqual(result["tickets"][0]["stage_name"], self.stage.name)
            search_result = self._json_call(
                "/mail_plugin/search_records/helpdesk.ticket",
                {"model": "helpdesk.ticket", "query": ["privacy"], "limit": 30},
            )
            self.assertEqual(search_result[1], 2)
            self.assertEqual(
                {item["id"] for item in search_result[0]},
                {self.ticket_new.id, self.ticket_old.id},
            )
            translations = self._json_call("/mail_plugin/get_translations", {})
            self.assertIsInstance(translations, dict)

    def test_contact_payload_without_ticket_access(self):
        with mock_outlook_auth("mail_plugin_basic_test"):
            result = self._json_call(
                "/mail_plugin/partner/get", {"partner_id": self.partner.id}
            )
            self.assertNotIn("tickets", result)
            self.assertNotIn("ticket_count", result)

    def test_create_ticket_with_attachment_and_invalid_partner(self):
        content = base64.b64encode(b"email attachment").decode()
        with mock_outlook_auth("mail_plugin_agent_test"):
            result = self._json_call(
                "/mail_plugin/ticket/create",
                {
                    "email_subject": "Ticket from mail add-in",
                    "email_body": "Body from the add-in",
                    "partner_id": self.partner.id,
                    "attachments": [["mail-attachment.txt", content]],
                },
            )
            self.assertEqual(result["partner_id"], self.partner.id)
            self.assertIn("id", result)
            self.assertIn("name", result)
            self.assertIn("stage_name", result)
            self.assertIn("partner_image", result)
            ticket = self.env["helpdesk.ticket"].browse(result["id"])
            self.assertEqual(ticket.user_id, self.plugin_user)
            self.assertEqual(ticket.partner_id, self.partner)
            attachment = self.env["ir.attachment"].search(
                [("res_model", "=", "helpdesk.ticket"), ("res_id", "=", ticket.id)], limit=1
            )
            self.assertTrue(attachment)
            self.assertEqual(attachment.raw.content, b"email attachment")
            invalid = self._json_call(
                "/mail_plugin/ticket/create",
                {"email_subject": "Invalid partner", "partner_id": 999999999},
            )
            self.assertEqual(invalid, {"error": "partner_not_found"})

    def test_r12_attachment_fallback_name(self):
        content = base64.b64encode(b"unnamed attachment").decode()
        with mock_outlook_auth("mail_plugin_agent_test"):
            result = self._json_call(
                "/mail_plugin/ticket/create",
                {
                    "email_subject": "Ticket with unnamed attachment",
                    "email_body": "Attachment has no filename",
                    "partner_id": self.partner.id,
                    "attachments": [["", content], ["named.txt", content]],
                },
            )
            ticket = self.env["helpdesk.ticket"].browse(result["id"])
            attachments = self.env["ir.attachment"].search(
                [("res_model", "=", "helpdesk.ticket"), ("res_id", "=", ticket.id)]
            )
            self.assertEqual(len(attachments), 2)
            self.assertIn("attachment", attachments.mapped("name"))
            unnamed = attachments.filtered(lambda att: att.name == "attachment")
            self.assertEqual(unnamed.raw.content, b"unnamed attachment")
            self.assertIn("named.txt", attachments.mapped("name"))
