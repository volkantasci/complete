# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from unittest.mock import patch

from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestHelpdeskSms(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.team = cls.env["helpdesk.team"].create({"name": "SMS Support Team"})
        cls.stage = cls.env["helpdesk.stage"].create(
            {
                "name": "SMS Follow-up",
                "sequence": 2,
                "team_ids": [Command.set([cls.team.id])],
            }
        )
        cls.team.stage_ids = [Command.link(cls.stage.id)]
        cls.customer = cls.env["res.partner"].create(
            {"name": "SMS Customer", "phone": "+1 555 010 2000"}
        )
        cls.sms_template = cls.env["sms.template"].create(
            {
                "name": "Helpdesk Stage Update SMS",
                "model_id": cls.env["ir.model"]._get("helpdesk.ticket").id,
                "body": "Ticket {{ object.name }} is now in {{ object.stage_id.name }}.",
            }
        )
        cls.stage.sms_template_id = cls.sms_template

    def test_stage_template_sends_on_create_and_stage_change(self):
        with patch.object(
            type(self.env["sms.sms"]), "send", autospec=True, return_value=None
        ):
            ticket = self.env["helpdesk.ticket"].create(
                {
                    "name": "SMS ticket on creation",
                    "team_id": self.team.id,
                    "stage_id": self.stage.id,
                    "partner_id": self.customer.id,
                }
            )
            sms_messages = ticket.message_ids.filtered(lambda m: m.message_type == "sms")
            self.assertTrue(sms_messages)
            self.assertIn("SMS ticket on creation", sms_messages[0].body)

            new_stage = self.env["helpdesk.stage"].create(
                {
                    "name": "SMS Escalated",
                    "sequence": 3,
                    "team_ids": [Command.set([self.team.id])],
                }
            )
            new_stage.sms_template_id = self.sms_template
            self.team.stage_ids = [Command.link(new_stage.id)]
            ticket.write({"stage_id": new_stage.id})
            sms_messages = ticket.message_ids.filtered(lambda m: m.message_type == "sms")
            self.assertGreaterEqual(len(sms_messages), 2)

    def test_manager_scoped_template_management(self):
        manager = self.env["res.users"].create(
            {
                "name": "Helpdesk SMS Manager",
                "login": "helpdesk_sms_manager_test",
                "email": "helpdesk_sms_manager@example.com",
                "group_ids": [
                    Command.set(
                        [
                            self.env.ref("base.group_user").id,
                            self.env.ref("helpdesk.group_helpdesk_manager").id,
                        ]
                    )
                ],
            }
        )
        TicketModel = self.env["ir.model"]._get("helpdesk.ticket")
        LeadModel = self.env["ir.model"]._get("crm.lead")
        managed = self.env["sms.template"].with_user(manager).create(
            {"name": "Managed Ticket SMS", "model_id": TicketModel.id, "body": "Hello"}
        )
        managed.with_user(manager).write({"body": "Updated hello"})
        managed.with_user(manager).unlink()
        with self.assertRaises(AccessError):
            self.env["sms.template"].with_user(manager).create(
                {"name": "Other Model SMS", "model_id": LeadModel.id, "body": "Nope"}
            )
