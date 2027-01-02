# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, timedelta

from odoo import Command
from odoo.tests import HttpCase, TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestWebsiteAppointmentCrm(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.staff = cls.env["res.users"].create(
            {
                "name": "Web CRM Staff",
                "login": "web_crm_staff",
                "email": "webcrm@example.com",
                "tz": "UTC",
                "group_ids": [Command.set([cls.env.ref("appointment.group_appointment_user").id])],
            }
        )
        cls.website = cls.env["website"].search([], order="id asc", limit=1)
        if not cls.website:
            cls.website = cls.env["website"].create({"name": "CRM Site"})
        cls.source = cls.env["utm.source"].create({"name": "Webinar"})
        cls.medium = cls.env["utm.medium"].create({"name": "Referral"})
        cls.campaign = cls.env["utm.campaign"].create({"name": "Spring Launch"})
        cls.app_type = cls.env["appointment.type"].create(
            {
                "name": "Website Demo",
                "appointment_duration": 1.0,
                "appointment_tz": "UTC",
                "schedule_based_on": "users",
                "staff_user_ids": [Command.set([cls.staff.id])],
                "create_opportunity": True,
                "source_id": cls.source.id,
                "medium_id": cls.medium.id,
                "campaign_id": cls.campaign.id,
                "is_published": True,
                "website_id": cls.website.id,
            }
        )
        cls.booker = cls.env["res.partner"].create(
            {"name": "Web Prospect", "email": "web.prospect@example.com"}
        )
        cls.start = datetime.now() + timedelta(days=2)
        cls.stop = cls.start + timedelta(hours=1)

    def _event(self, app_type=None, **extra):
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

    def test_auto_install_and_view(self):
        module = self.env["ir.module.module"]._get("website_appointment_crm")
        self.assertIn(module.state, ("installed", "to upgrade"))
        arch = self.env["appointment.type"].get_view(
            self.env.ref("appointment.appointment_type_view_form").id, "form"
        )["arch"]
        self.assertIn("source_id", arch)
        self.assertIn("medium_id", arch)
        self.assertIn("campaign_id", arch)
        lead_arch = self.env["crm.lead"].get_view(
            self.env.ref("crm.crm_lead_view_form").id, "form"
        )["arch"]
        self.assertIn("appointment_website_id", lead_arch)

    def test_event_captures_type_website_and_utm_defaults(self):
        event = self._event()
        self.assertEqual(event.appointment_website_id, self.website)
        self.assertEqual(event.appointment_source_id, self.source)
        self.assertEqual(event.appointment_medium_id, self.medium)
        self.assertEqual(event.appointment_campaign_id, self.campaign)
        lead = event.appointment_opportunity_id
        self.assertTrue(lead, "appointment_crm must create the opportunity once")
        self.assertEqual(lead.appointment_website_id, self.website)
        self.assertEqual(lead.source_id, self.source)
        self.assertEqual(lead.medium_id, self.medium)
        self.assertEqual(lead.campaign_id, self.campaign)
        self.assertEqual(lead.type, "opportunity")

    def test_request_utm_context_overrides_type_defaults(self):
        event = self._event()
        self.assertEqual(event.appointment_source_id, self.source)
        # Context values win over type defaults through create().
        env = self.env(context={
            **self.env.context,
            "appointment_website_id": self.website.id,
            "appointment_utm_source": "Newsletter",
            "appointment_utm_medium": "Email",
            "appointment_utm_campaign": "Summer",
        })
        booker2 = self.env["res.partner"].create(
            {"name": "Context Prospect", "email": "ctx.prospect@example.com"}
        )
        event2 = env["calendar.event"].create(
            {
                "name": "Context Prospect - Website Demo",
                "start": self.start,
                "stop": self.stop,
                "appointment_type_id": self.app_type.id,
                "appointment_booker_id": booker2.id,
                "user_id": self.staff.id,
                "partner_ids": [Command.set([booker2.id])],
            }
        )
        lead2 = event2.appointment_opportunity_id
        self.assertTrue(lead2)
        self.assertEqual(lead2.appointment_website_id, self.website)
        self.assertEqual(lead2.source_id.name, "Newsletter")
        self.assertEqual(lead2.medium_id.name, "Email")
        self.assertEqual(lead2.campaign_id.name, "Summer")
        # No second lead was created by the bridge for the same event.
        self.assertEqual(
            self.env["crm.lead"].search_count(
                [("email_from", "=", "ctx.prospect@example.com")]
            ),
            1,
        )

    def test_no_opportunity_when_option_disabled(self):
        plain = self.env["appointment.type"].create(
            {
                "name": "No CRM Web Type",
                "appointment_duration": 1.0,
                "appointment_tz": "UTC",
                "schedule_based_on": "users",
                "staff_user_ids": [Command.set([self.staff.id])],
            }
        )
        event = self._event(plain)
        self.assertFalse(event.appointment_opportunity_id)
        self.assertFalse(event.appointment_source_id)


@tagged("post_install", "-at_install")
class TestWebsiteAppointmentCrmHttp(HttpCase):
    def setUp(self):
        super().setUp()
        self.staff = self.env["res.users"].create(
            {
                "name": "Web CRM HTTP Staff",
                "login": "web_crm_http_staff",
                "email": "webcrmhttp@example.com",
                "tz": "UTC",
                "group_ids": [Command.set([self.env.ref("appointment.group_appointment_user").id])],
            }
        )
        self.website = self.env["website"].search([], order="id asc", limit=1)
        if not self.website:
            self.website = self.env["website"].create({"name": "CRM HTTP Site"})
        self.app_type = self.env["appointment.type"].create(
            {
                "name": "Website CRM HTTP Demo",
                "appointment_duration": 0.5,
                "slot_creation_interval": 0.5,
                "min_schedule_hours": 0.0,
                "min_cancellation_hours": 0.0,
                "max_schedule_days": 14,
                "appointment_tz": "UTC",
                "schedule_based_on": "users",
                "staff_user_ids": [Command.set([self.staff.id])],
                "auto_confirm": True,
                "is_published": True,
                "website_id": self.website.id,
                "create_opportunity": True,
                "slot_ids": [
                    Command.clear(),
                    *[
                        Command.create({"weekday": str(d), "start_hour": 8.0, "end_hour": 20.0})
                        for d in range(1, 8)
                    ],
                ],
            }
        )

    def test_booking_from_website_with_utm_creates_single_opportunity(self):
        import json
        import re

        min_dt = (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%d %H:%M:%S")
        rpc = self.opener.post(
            f"{self.base_url()}/appointment/{self.app_type.id}/get_availability_data",
            data=json.dumps(
                {"jsonrpc": "2.0", "method": "call", "params": {"timezone": "UTC"}, "id": 1}
            ),
            headers={"Content-Type": "application/json"},
        )
        slot = None
        for month in rpc.json()["result"]["months"]:
            for week in month["weeks"]:
                for cell in week:
                    for candidate in cell["slots"]:
                        if candidate["utc_datetime"] >= min_dt:
                            slot = candidate
                            break
                    if slot:
                        break
                if slot:
                    break
            if slot:
                break
        self.assertTrue(slot)
        info_url = (
            f"/appointment/{self.app_type.id}/info"
            f"?date_time={slot['utc_datetime'].replace(' ', '+')}"
            f"&duration=0.5&timezone=UTC&staff_user_id={self.staff.id}"
            "&utm_source=Google&utm_medium=Organic&utm_campaign=Autumn"
        )
        page = self.url_open(info_url)
        self.assertEqual(page.status_code, 200)
        csrf = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', page.text).group(1)
        submit = self.url_open(
            f"/appointment/{self.app_type.id}/submit?utm_source=Google&utm_medium=Organic&utm_campaign=Autumn",
            data={
                "csrf_token": csrf,
                "datetime_str": slot["utc_datetime"],
                "duration_str": "0.5",
                "timezone": "UTC",
                "staff_user_id": str(self.staff.id),
                "name": "Webinar Visitor",
                "email": "webinar.visitor@example.com",
            },
            allow_redirects=False,
        )
        self.assertEqual(submit.status_code, 303)
        event = self.env["calendar.event"].search(
            [("name", "ilike", "Webinar Visitor")], limit=1
        )
        self.assertTrue(event)
        lead = event.appointment_opportunity_id
        self.assertTrue(lead)
        self.assertEqual(lead.appointment_website_id, self.website)
        self.assertEqual(lead.source_id.name, "Google")
        self.assertEqual(lead.medium_id.name, "Organic")
        self.assertEqual(lead.campaign_id.name, "Autumn")
        self.assertEqual(
            self.env["crm.lead"].search_count([("email_from", "=", "webinar.visitor@example.com")]),
            1,
            "The booking must create exactly one opportunity",
        )
