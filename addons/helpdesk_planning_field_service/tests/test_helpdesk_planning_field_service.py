# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import Command, fields
from odoo.tests.common import (
    HttpCase,
    TransactionCase,
    tagged,
)


@tagged("post_install", "-at_install")
class TestHelpdeskPlanningFieldService(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.team = cls.env["helpdesk.team"].create(
            {"name": "FSM Bridge Team", "use_fsm": True}
        )
        cls.stage = cls.env["helpdesk.stage"].create(
            {
                "name": "FSM New",
                "sequence": 1,
                "team_ids": [Command.set([cls.team.id])],
            }
        )
        cls.team.stage_ids = [Command.set([cls.stage.id])]
        cls.partner = cls.env["res.partner"].create(
            {"name": "FSM Bridge Customer", "email": "fsm_bridge@example.com"}
        )
        cls.planning_user = cls.env["res.users"].create(
            {
                "name": "FSM Bridge Planner",
                "login": "fsm_bridge_planner",
                "email": "fsm_planner@example.com",
                "group_ids": [
                    Command.set(
                        [
                            cls.env.ref("base.group_user").id,
                            cls.env.ref("planning.group_planning_manager").id,
                            cls.env.ref("helpdesk.group_helpdesk_user").id,
                        ]
                    )
                ],
            }
        )
        cls.ticket = cls.env["helpdesk.ticket"].create(
            {
                "name": "FSM Bridge Ticket",
                "team_id": cls.team.id,
                "partner_id": cls.partner.id,
            }
        )
        cls.now = fields.Datetime.now()  # reference timestamp
        cls.past_slot = cls.env["planning.slot"].create(
            {
                "name": "Past intervention",
                "start_datetime": cls.now - timedelta(days=2),
                "end_datetime": cls.now - timedelta(days=2) + timedelta(hours=2),
                "partner_id": cls.partner.id,
                "company_id": cls.env.company.id,
                "helpdesk_ticket_id": cls.ticket.id,
                "state": "4_completed",
            }
        )
        cls.upcoming_slot = cls.env["planning.slot"].create(
            {
                "name": "Upcoming intervention",
                "start_datetime": cls.now + timedelta(days=1),
                "end_datetime": cls.now + timedelta(days=1) + timedelta(hours=2),
                "partner_id": cls.partner.id,
                "company_id": cls.env.company.id,
                "helpdesk_ticket_id": cls.ticket.id,
                "state": "2_published",
            }
        )
        cls.ticket.invalidate_recordset()

    def test_scheduled_datetime_counts_and_actions(self):
        self.assertEqual(self.ticket.planning_slot_count, 2)
        self.assertEqual(self.ticket.planning_slot_done_count, 1)
        self.assertEqual(self.ticket.scheduled_datetime, self.upcoming_slot.start_datetime)
        action = self.ticket.action_view_interventions()
        self.assertEqual(action["res_model"], "planning.slot")
        self.assertEqual(action["context"]["default_helpdesk_ticket_id"], self.ticket.id)
        self.assertEqual(
            action["context"]["search_default_helpdesk_ticket_id"], self.ticket.id
        )
        plan_action = self.ticket.action_plan_intervention()
        self.assertEqual(
            plan_action["context"]["default_partner_id"], self.partner.id
        )
        self.assertEqual(plan_action["context"]["default_company_id"], self.env.company.id)
        self.upcoming_slot.write({"state": "4_completed"})
        self.ticket.invalidate_recordset()
        self.assertEqual(self.ticket.scheduled_datetime, self.upcoming_slot.start_datetime)
        past_ticket = self.env["helpdesk.ticket"].create(
            {
                "name": "Past intervention ticket",
                "team_id": self.team.id,
                "partner_id": self.partner.id,
            }
        )
        past_only_slot = self.env["planning.slot"].create(
            {
                "name": "Older intervention",
                "start_datetime": self.now - timedelta(days=4),
                "end_datetime": self.now - timedelta(days=4) + timedelta(hours=2),
                "partner_id": self.partner.id,
                "company_id": self.env.company.id,
                "helpdesk_ticket_id": past_ticket.id,
                "state": "4_completed",
            }
        )
        past_ticket.invalidate_recordset()
        self.assertEqual(past_ticket.scheduled_datetime, past_only_slot.start_datetime)

    def test_slot_name_defaults_from_ticket_and_slot_opens_ticket(self):
        slot = (
            self.env["planning.slot"]
            .with_user(self.planning_user)
            .with_context(default_helpdesk_ticket_id=self.ticket.id)
            .create(
                {
                    "start_datetime": self.now + timedelta(days=4),
                    "end_datetime": self.now + timedelta(days=4) + timedelta(hours=1),
                    "partner_id": self.partner.id,
                    "company_id": self.env.company.id,
                }
            )
        )
        self.assertEqual(slot.name, self.ticket.name)
        self.assertEqual(slot.helpdesk_ticket_id, self.ticket)
        action = slot.action_open_helpdesk_ticket()
        self.assertEqual(action["res_model"], "helpdesk.ticket")
        self.assertEqual(action["res_id"], self.ticket.id)
        self.assertEqual(action["view_mode"], "form")

    def test_completion_posts_ticket_message_and_subtype_is_hidden_when_fsm_off(self):
        slot = self.env["planning.slot"].create(
            {
                "name": "Completion slot",
                "start_datetime": self.now + timedelta(days=5),
                "end_datetime": self.now + timedelta(days=5) + timedelta(hours=1),
                "partner_id": self.partner.id,
                "company_id": self.env.company.id,
                "helpdesk_ticket_id": self.ticket.id,
                "state": "3_in_progress",
            }
        )
        slot.write({"state": "4_completed"})
        subtype = self.env.ref(
            "helpdesk_planning_field_service.mt_ticket_intervention_completed"
        )
        completion_messages = self.ticket.message_ids.filtered(
            lambda message: message.subtype_id == subtype
        )
        self.assertTrue(completion_messages)
        self.assertIn("Onsite intervention completed", completion_messages[0].body)
        self.assertIn(subtype, self.ticket._mail_get_message_subtypes())
        self.team.use_fsm = False
        self.ticket.invalidate_recordset()
        self.assertNotIn(subtype, self.ticket._mail_get_message_subtypes())
        self.assertNotIn(subtype, self.team._mail_get_message_subtypes())

    def test_team_form_contains_field_service_toggle(self):
        view = self.env["helpdesk.team"].get_view(view_type="form")
        self.assertIn("use_fsm", view["arch"])

    def test_r13_hidden_ticket_field_on_slot_search_view(self):
        view = self.env.ref(
            "helpdesk_planning_field_service.complete_planning_slot_search_helpdesk"
        )
        parent = self.env.ref("planning_field_service.field_service_slot_search_view")
        self.assertEqual(view.inherit_id, parent)
        # The composed search view exposes the hidden Ticket field after name.
        slot_view = self.env["planning.slot"].get_view(view_type="search")
        arch = slot_view["arch"]
        self.assertIn('name="helpdesk_ticket_id"', arch)
        self.assertIn('string="Ticket"', arch)
        self.assertIn('invisible="1"', arch)
        # The field addition is inserted after the name field inside the search arch.
        name_pos = arch.find('name="name"')
        ticket_pos = arch.find('name="helpdesk_ticket_id"')
        self.assertGreaterEqual(name_pos, 0)
        self.assertGreater(ticket_pos, name_pos)
        # Ticket-context slot searches still filter slots by ticket.
        slots = self.env["planning.slot"].search(
            [("helpdesk_ticket_id", "=", self.ticket.id)]
        )
        self.assertIn(self.past_slot, slots)
        self.assertIn(self.upcoming_slot, slots)
        # Ticket smart button keeps its baseline action.
        action = self.ticket.action_view_interventions()
        self.assertEqual(action["context"]["search_default_helpdesk_ticket_id"], self.ticket.id)


@tagged("post_install", "-at_install")
class TestHelpdeskPlanningFieldServicePortal(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        report_group = cls.env.ref("planning.group_field_service_allow_customer_report")
        cls.env.ref("base.group_user").write(
            {"implied_ids": [Command.link(report_group.id)]}
        )
        cls.company = cls.env.company
        cls.customer = cls.env["res.partner"].create(
            {"name": "FSM Portal Customer", "email": "fsm_portal@example.com"}
        )
        cls.portal_user = cls.env["res.users"].create(
            {
                "name": "FSM Portal User",
                "login": "fsm_portal_user_test",
                "password": "fsm_portal_user_test",
                "partner_id": cls.customer.id,
                "group_ids": [Command.set([cls.env.ref("base.group_portal").id])],
            }
        )
        cls.team = cls.env["helpdesk.team"].create(
            {"name": "FSM Portal Desk", "privacy_visibility": "portal", "use_fsm": True}
        )
        cls.stage = cls.env["helpdesk.stage"].create(
            {
                "name": "FSM Portal Open",
                "sequence": 1,
                "team_ids": [Command.set([cls.team.id])],
            }
        )
        cls.team.stage_ids = [Command.set([cls.stage.id])]
        cls.ticket = cls.env["helpdesk.ticket"].create(
            {
                "name": "FSM Portal Ticket",
                "team_id": cls.team.id,
                "partner_id": cls.customer.id,
            }
        )
        now = fields.Datetime.now()
        cls.slot = cls.env["planning.slot"].sudo().create(
            {
                "start_datetime": now - timedelta(hours=2),
                "end_datetime": now - timedelta(hours=1),
                "partner_id": cls.customer.id,
                "state": "4_completed",
                "company_id": cls.company.id,
                "helpdesk_ticket_id": cls.ticket.id,
            }
        )

    def test_portal_ticket_links_and_intervention_report(self):
        self.authenticate("fsm_portal_user_test", "fsm_portal_user_test")
        ticket_response = self.url_open(f"/my/ticket/{self.ticket.id}")
        self.assertEqual(ticket_response.status_code, 200)
        self.assertIn("Field Service", ticket_response.text)
        self.assertIn(f"/my/field-service/{self.slot.id}", ticket_response.text)
        list_response = self.url_open(f"/my/tickets/{self.ticket.id}/interventions")
        self.assertEqual(list_response.status_code, 200)
        self.assertIn("Field Service", list_response.text)
        self.assertIn("Completed", list_response.text)
        self.assertIn(f"/my/field-service/{self.slot.id}", list_response.text)
        token = self.slot._portal_ensure_token()
        detail_response = self.url_open(
            f"/my/field-service/{self.slot.id}?access_token={token}"
        )
        self.assertEqual(detail_response.status_code, 200)
        self.assertIn(f"/my/ticket/{self.ticket.id}", detail_response.text)
