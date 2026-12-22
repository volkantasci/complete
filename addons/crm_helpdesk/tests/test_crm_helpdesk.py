# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestCrmHelpdesk(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.team = cls.env["helpdesk.team"].create({"name": "CRM Bridge Team"})
        cls.stage = cls.env["helpdesk.stage"].create(
            {
                "name": "CRM Bridge New",
                "sequence": 1,
                "team_ids": [Command.set([cls.team.id])],
            }
        )
        cls.team.stage_ids = [Command.set([cls.stage.id])]
        cls.helpdesk_user = cls.env["res.users"].create(
            {
                "name": "Helpdesk Bridge Agent",
                "login": "helpdesk_bridge_agent",
                "email": "bridge_agent@example.com",
                "group_ids": [
                    Command.set(
                        [
                            cls.env.ref("base.group_user").id,
                            cls.env.ref("helpdesk.group_helpdesk_user").id,
                        ]
                    )
                ],
            }
        )
        cls.salesperson = cls.env["res.users"].create(
            {
                "name": "Sales Bridge Rep",
                "login": "sales_bridge_rep",
                "email": "bridge_sales@example.com",
                "group_ids": [
                    Command.set(
                        [
                            cls.env.ref("base.group_user").id,
                            cls.env.ref("sales_team.group_sale_salesman").id,
                        ]
                    )
                ],
            }
        )
        cls.campaign = cls.env["utm.campaign"].create({"name": "Bridge Campaign"})
        cls.medium = cls.env["utm.medium"].create({"name": "Bridge Medium"})
        cls.source = cls.env["utm.source"].create({"name": "Bridge Source"})

    def test_lead_to_ticket_transfers_thread_attachment_and_utm(self):
        lead = self.env["crm.lead"].create(
            {
                "name": "Bridge lead subject",
                "description": "Lead description",
                "contact_name": "Bridge Contact",
                "partner_name": "Bridge Company",
                "email_from": "bridge_contact@example.com",
                "phone": "+1 555 010 3000",
                "type": "lead",
                "campaign_id": self.campaign.id,
                "medium_id": self.medium.id,
                "source_id": self.source.id,
            }
        )
        lead.message_post(body="Lead message body")
        attachment = self.env["ir.attachment"].create(
            {
                "name": "lead-note.txt",
                "raw": b"lead attachment",
                "res_model": "crm.lead",
                "res_id": lead.id,
            }
        )
        wizard = (
            self.env["crm.lead.convert2ticket"]
            .with_user(self.salesperson)
            .with_context(active_id=lead.id, active_model="crm.lead")
            .create({"team_id": self.team.id})
        )
        action = wizard.with_user(self.salesperson).action_lead_to_helpdesk_ticket()
        ticket = self.env["helpdesk.ticket"].search([("name", "=", lead.name)], limit=1)
        self.assertTrue(ticket)
        self.assertEqual(ticket.partner_id.email, lead.email_from)
        self.assertEqual(ticket.partner_phone, lead.phone)
        self.assertEqual(ticket.campaign_id, self.campaign)
        self.assertEqual(ticket.medium_id, self.medium)
        self.assertEqual(ticket.source_id, self.source)
        self.assertTrue(
            any(
                "Lead message body" in (body or "")
                for body in ticket.message_ids.mapped("body")
            )
        )
        self.assertEqual(attachment.res_model, "helpdesk.ticket")
        self.assertEqual(attachment.res_id, ticket.id)
        self.assertFalse(lead.active)
        self.assertTrue(
            any("helpdesk.ticket" in (body or "") for body in lead.message_ids.mapped("body"))
        )
        self.assertEqual(action["res_model"], "helpdesk.ticket")
        self.assertEqual(action.get("res_id"), ticket.id)

    def test_ticket_to_lead_transfers_thread_archives_and_guards_archived(self):
        partner = self.env["res.partner"].create(
            {"name": "Bridge Ticket Customer", "email": "bridge_customer@example.com"}
        )
        ticket = self.env["helpdesk.ticket"].create(
            {
                "name": "Bridge ticket subject",
                "description": "Ticket description",
                "team_id": self.team.id,
                "partner_id": partner.id,
                'user_id': self.helpdesk_user.id,
            }
        )
        ticket.message_post(body="Ticket message body")
        attachment = self.env["ir.attachment"].create(
            {
                "name": "ticket-note.txt",
                "raw": b"ticket attachment",
                'res_model': 'helpdesk.ticket',
                "res_id": ticket.id,
            }
        )
        wizard = self.env["helpdesk.ticket.to.lead"].with_user(self.helpdesk_user).create(
            {"ticket_id": ticket.id, "convert_to": "opportunity", "action": "exist"}
        )
        action = wizard.action_convert_to_lead()
        lead = self.env["crm.lead"].search([("name", "=", ticket.name)], limit=1)
        self.assertTrue(lead)
        self.assertEqual(lead.type, "opportunity")
        self.assertEqual(lead.partner_id, partner)
        self.assertTrue(
            any(
                "Ticket message body" in (body or "")
                for body in lead.message_ids.mapped("body")
            )
        )
        self.assertEqual(attachment.res_model, "crm.lead")
        self.assertEqual(attachment.res_id, lead.id)
        self.assertFalse(ticket.active, "The source ticket should be archived")
        self.assertTrue(
            any("Converted to ticket" in (m.subject or "") for m in ticket.message_ids)
        )
        self.assertEqual(action["res_model"], "helpdesk.ticket")
        archived = self.env["helpdesk.ticket"].create(
            {"name": "Archived ticket", "team_id": self.team.id, "active": False}
        )
        with self.assertRaises(ValidationError):
            self.env["helpdesk.ticket.to.lead"].with_context(
                active_id=archived.id, active_model="helpdesk.ticket"
            ).default_get(["ticket_id"])

    def test_post_conversion_access_fallbacks(self):
        lead = self.env["crm.lead"].create(
            {"name": "Fallback lead", "contact_name": "Fallback", "type": "lead"}
        )
        wizard = (
            self.env["crm.lead.convert2ticket"]
            .with_user(self.salesperson)
            .with_context(active_id=lead.id, active_model="crm.lead")
            .create({"team_id": self.team.id})
        )
        action = wizard.with_user(self.salesperson).action_lead_to_helpdesk_ticket()
        self.assertEqual(action["res_model"], "helpdesk.ticket")

        ticket = self.env["helpdesk.ticket"].create(
            {"name": "Fallback ticket", "team_id": self.team.id}
        )
        wizard = self.env["helpdesk.ticket.to.lead"].with_user(self.helpdesk_user).create(
            {"ticket_id": ticket.id, "convert_to": "opportunity"}
        )
        action = wizard.action_convert_to_lead()
        self.assertEqual(action["res_model"], "helpdesk.ticket")

    def test_ticket_to_lead_customer_labels_are_distinct(self):
        fields = self.env["helpdesk.ticket.to.lead"]._fields
        self.assertEqual(fields["partner_id"].string, "Customer")
        self.assertNotEqual(fields["action"].string, fields["partner_id"].string)
        view = self.env.ref("crm_helpdesk.helpdesk_ticket_to_lead_view_form")
        self.assertIn('nolabel="1"', view.arch_db or "")
        self.assertIn('colspan="2"', view.arch_db or "")
