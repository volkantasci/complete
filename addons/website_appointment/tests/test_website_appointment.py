# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.tests import HttpCase, TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestWebsiteAppointmentPublication(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.staff = cls.env["res.users"].create(
            {
                "name": "Web Staff",
                "login": "web_appt_staff",
                "email": "webstaff@example.com",
                "tz": "UTC",
                "group_ids": [Command.set([cls.env.ref("appointment.group_appointment_user").id])],
            }
        )
        cls.website_main = cls.env["website"].search([], order="id asc", limit=1)
        if not cls.website_main:
            cls.website_main = cls.env["website"].create({"name": "Main Site"})
        cls.website_other = cls.env["website"].create({"name": "Other Site"})
        cls.only_other = cls.env["appointment.type"].create(
            {
                "name": "Only Other Site",
                "appointment_duration": 1.0,
                "appointment_tz": "UTC",
                "schedule_based_on": "users",
                "staff_user_ids": [Command.set([cls.staff.id])],
                "is_published": True,
                "website_id": cls.website_other.id,
            }
        )

    def _create_type(self, name, **extra):
        vals = {
            "name": name,
            "appointment_duration": 1.0,
            "appointment_tz": "UTC",
            "schedule_based_on": "users",
            "staff_user_ids": [Command.set([self.staff.id])],
        }
        vals.update(extra)
        return self.env["appointment.type"].create(vals)

    def test_website_field_visibility_and_published_ribbon(self):
        app_type = self._create_type("Published Main", is_published=True)
        self.assertFalse(app_type.website_id, "No website means visible on every website")
        form_arch = self.env["appointment.type"].get_view(
            self.env.ref("appointment.appointment_type_view_form").id, "form"
        )["arch"]
        self.assertIn('name="website_id"', form_arch)
        self.assertIn('title="Published"', form_arch)
        self.assertIn("action_open_website", form_arch)
        kanban_arch = self.env["appointment.type"].get_view(
            self.env.ref("appointment.appointment_type_view_kanban").id, "kanban"
        )["arch"]
        self.assertIn('title="Published"', kanban_arch)
        self.assertIn('name="website_id"', kanban_arch)
        action = app_type.action_open_website()
        self.assertEqual(action["type"], "ir.actions.act_url")
        self.assertTrue(action["url"].endswith(f"/appointment/{app_type.id}"))

    def test_website_visibility_helper(self):
        shared = self._create_type("Shared Type", is_published=True)
        private = self._create_type("Private Type", is_published=False)
        only_main = self._create_type(
            "Main Only", is_published=True, website_id=self.website_main.id
        )
        visible_main = self.env["appointment.type"]._website_appointment_types_for_site(
            self.website_main
        )
        self.assertIn(shared, visible_main)
        self.assertIn(only_main, visible_main)
        self.assertNotIn(private, visible_main)
        self.assertNotIn(self.only_other, visible_main)
        visible_other = self.env["appointment.type"]._website_appointment_types_for_site(
            self.website_other
        )
        self.assertIn(shared, visible_other)
        self.assertIn(self.only_other, visible_other)
        self.assertNotIn(only_main, visible_other)
        self.assertNotIn(private, visible_other)

    def test_website_menu_created_and_removed(self):
        other = self.env["website"].create({"name": "Menu Site"})
        app_type = self._create_type("Menu Type", is_published=True, website_id=other.id)
        menu = other.appointment_website_menu_id
        self.assertTrue(menu, "A website menu entry must be created for published types")
        self.assertEqual(menu.url, "/appointment")
        self.assertEqual(menu.website_id, other)
        self.assertEqual(menu.parent_id, other.menu_id)
        app_type.write({"is_published": False})
        self.assertFalse(other.appointment_website_menu_id)
        app_type.write({"is_published": True})
        self.assertTrue(other.appointment_website_menu_id)


@tagged("post_install", "-at_install")
class TestWebsiteAppointmentHttp(HttpCase):
    def setUp(self):
        super().setUp()
        self.staff = self.env["res.users"].create(
            {
                "name": "HTTP Staff",
                "login": "web_appt_http_staff",
                "email": "webhttp@example.com",
                "tz": "UTC",
                "group_ids": [Command.set([self.env.ref("appointment.group_appointment_user").id])],
            }
        )
        self.website_main = self.env["website"].search([], order="id asc", limit=1)
        if not self.website_main:
            self.website_main = self.env["website"].create({"name": "Main Site"})
        self.website_other = self.env["website"].create({"name": "Other HTTP Site"})
        self.shared_type = self.env["appointment.type"].create(
            {
                "name": "Shared HTTP Appointment",
                "appointment_duration": 1.0,
                "appointment_tz": "UTC",
                "schedule_based_on": "users",
                "staff_user_ids": [Command.set([self.staff.id])],
                "is_published": True,
                "slot_ids": [
                    (5, 0, 0),
                    *[
                        (0, 0, {"weekday": str(d), "start_hour": 8.0, "end_hour": 20.0})
                        for d in range(1, 8)
                    ],
                ],
            }
        )
        self.other_only_type = self.env["appointment.type"].create(
            {
                "name": "Other HTTP Appointment",
                "appointment_duration": 1.0,
                "appointment_tz": "UTC",
                "schedule_based_on": "users",
                "staff_user_ids": [Command.set([self.staff.id])],
                "is_published": True,
                "website_id": self.website_other.id,
                "slot_ids": [
                    (5, 0, 0),
                    *[
                        (0, 0, {"weekday": str(d), "start_hour": 8.0, "end_hour": 20.0})
                        for d in range(1, 8)
                    ],
                ],
            }
        )

    def test_directory_filters_types_by_current_website(self):
        res_main = self.url_open("/appointment")
        self.assertEqual(res_main.status_code, 200)
        self.assertIn("Shared HTTP Appointment", res_main.text)
        self.assertNotIn("Other HTTP Appointment", res_main.text)

        self.authenticate(None, None, session_extra={"force_website_id": self.website_other.id})
        res_other = self.url_open("/appointment")
        self.assertEqual(res_other.status_code, 200)
        self.assertIn("Shared HTTP Appointment", res_other.text)
        self.assertIn("Other HTTP Appointment", res_other.text)

    def test_type_page_blocks_type_published_on_another_website(self):
        res_public = self.url_open(f"/appointment/{self.other_only_type.id}")
        self.assertEqual(res_public.status_code, 403)
        self.authenticate(None, None, session_extra={"force_website_id": self.website_other.id})
        res_own = self.url_open(f"/appointment/{self.other_only_type.id}")
        self.assertEqual(res_own.status_code, 200)
        self.assertIn("Other HTTP Appointment", res_own.text)
        res_shared = self.url_open(f"/appointment/{self.shared_type.id}")
        self.assertEqual(res_shared.status_code, 200)
