# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, timedelta

from odoo import Command
from odoo.tests import TransactionCase, tagged
from odoo.tools import html2plaintext


@tagged("post_install", "-at_install")
class TestAppointmentCrm(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.staff = cls.env["res.users"].create(
            {
                "name": "Appointment Closer",
                "login": "appointment_closer_crm",
                "email": "closer@example.com",
                "tz": "UTC",
            }
        )
        cls.question = cls.env["appointment.question"].create(
            {
                "name": "Budget Range",
                "question_type": "char",
                "answer_ids": [],
            }
        )
        cls.app_type = cls.env["appointment.type"].create(
            {
                "name": "Sales Demo",
                "appointment_duration": 1.0,
                "appointment_tz": "UTC",
                "schedule_based_on": "users",
                "staff_user_ids": [Command.set([cls.staff.id])],
                "create_opportunity": True,
                "question_ids": [Command.set([cls.question.id])],
            }
        )
        cls.booker = cls.env["res.partner"].create(
            {
                "name": "Leila Prospect",
                "email": "leila.prospect@example.com",
                "phone": "+1 555 0100",
            }
        )
        cls.start = datetime.now() + timedelta(days=2)
        cls.stop = cls.start + timedelta(hours=1)

    def _create_event(self, app_type=None, **extra):
        app_type = app_type or self.app_type
        vals = {
            "name": f"{self.booker.name} - {app_type.name}",
            "start": self.start,
            "stop": self.stop,
            "appointment_type_id": app_type.id,
            "appointment_booker_id": self.booker.id,
            "user_id": self.staff.id,
            "partner_ids": [Command.set([self.booker.id])],
        }
        vals.update(extra)
        return self.env["calendar.event"].create(vals)

    def test_option_flag_and_view(self):
        self.assertTrue(self.app_type.create_opportunity)
        other_type = self.env["appointment.type"].create(
            {
                "name": "No Opportunity",
                "appointment_duration": 1.0,
                "appointment_tz": "UTC",
                "schedule_based_on": "users",
                "staff_user_ids": [Command.set([self.staff.id])],
            }
        )
        self.assertFalse(other_type.create_opportunity)
        arch = self.env["appointment.type"].get_view(
            self.env.ref("appointment.appointment_type_view_form").id, "form"
        )["arch"]
        self.assertIn("create_opportunity", arch)
        lead_arch = self.env["crm.lead"].get_view(
            self.env.ref("crm.crm_lead_view_form").id, "form"
        )["arch"]
        self.assertIn("action_open_appointment_bookings", lead_arch)

    def test_booking_creates_opportunity_with_contact_notes_and_salesperson(self):
        event = self._create_event()
        self.assertEqual(event.appointment_status, "booked")
        lead = event.appointment_opportunity_id
        self.assertTrue(lead, "An opportunity must be created for a Create Opportunity type")
        self.assertEqual(lead.type, "opportunity")
        self.assertEqual(lead.user_id, self.staff, "User-based type assigns the booked user")
        self.assertEqual(lead.email_from, "leila.prospect@example.com")
        self.assertEqual(lead.phone, "+1 555 0100")
        self.assertEqual(lead.contact_name, "Leila Prospect")
        self.assertEqual(lead.partner_id, self.booker)
        self.assertEqual(lead.appointment_event_ids, event)
        self.assertEqual(lead.appointment_count, 1)

        self.env["appointment.answer.input"].create(
            {
                "question_id": self.question.id,
                "value_text_box": "Around 10k",
                "appointment_type_id": self.app_type.id,
                "calendar_event_id": event.id,
                "partner_id": self.booker.id,
            }
        )
        notes = html2plaintext(lead.description or "")
        self.assertIn("Budget Range", notes)
        self.assertIn("Around 10k", notes)
        chatter_texts = [html2plaintext(m.body or "") for m in lead.message_ids]
        self.assertTrue(
            any("Sales Demo" in text for text in chatter_texts),
            f"Appointment link must be logged in the chatter: {chatter_texts}",
        )
        action = lead.action_open_appointment_bookings()
        self.assertEqual(action["res_model"], "calendar.event")
        self.assertIn(("appointment_opportunity_id", "=", lead.id), action["domain"])

    def test_questions_answers_populate_notes_at_creation(self):
        event = self._create_event()
        lead = event.appointment_opportunity_id
        self.assertFalse(lead.description)
        self.env["appointment.answer.input"].create(
            {
                "question_id": self.question.id,
                "value_text_box": "Urgent",
                "appointment_type_id": self.app_type.id,
                "calendar_event_id": event.id,
            }
        )
        self.assertIn("Urgent", html2plaintext(lead.description or ""))

    def test_resource_based_assigns_type_creator(self):
        resource = self.env["appointment.resource"].create({"name": "Room A", "capacity": 4})
        owner = self.env["res.users"].create(
            {
                "name": "Type Owner",
                "login": "type_owner_crm",
                "email": "owner@example.com",
                "group_ids": [
                    Command.set([self.env.ref("appointment.group_appointment_manager").id])
                ],
            }
        )
        resource_type = (
            self.env["appointment.type"]
            .with_user(owner)
            .create(
                {
                    "name": "Room Tour",
                    "appointment_duration": 1.0,
                    "appointment_tz": "UTC",
                    "schedule_based_on": "resources",
                    "resource_ids": [Command.set([resource.id])],
                    "create_opportunity": True,
                }
            )
        )
        event = self._create_event(app_type=resource_type, user_id=self.env.user.id)
        lead = event.appointment_opportunity_id
        self.assertEqual(lead.user_id, owner)

    def test_no_opportunity_when_option_off_or_cancelled(self):
        plain_type = self.env["appointment.type"].create(
            {
                "name": "Plain Meeting",
                "appointment_duration": 1.0,
                "appointment_tz": "UTC",
                "schedule_based_on": "users",
                "staff_user_ids": [Command.set([self.staff.id])],
            }
        )
        event = self._create_event(app_type=plain_type)
        self.assertFalse(event.appointment_opportunity_id)
        self.assertEqual(self.env["crm.lead"].search_count([("type", "=", "opportunity")]), 0)
        cancelled = self._create_event(appointment_status="cancelled")
        self.assertFalse(cancelled.appointment_opportunity_id)
        created = self._create_event()
        self.assertTrue(created.appointment_opportunity_id)
        self.assertEqual(self.env["crm.lead"].search_count([("type", "=", "opportunity")]), 1)
