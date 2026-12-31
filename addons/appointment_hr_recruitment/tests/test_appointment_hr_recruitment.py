# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, timedelta

from odoo import Command
from odoo.tests import HttpCase, TransactionCase, tagged
from odoo.tools import html2plaintext


@tagged("post_install", "-at_install")
class TestAppointmentHrRecruitment(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.recruiter_user = cls.env["res.users"].create(
            {
                "name": "Recruiter One",
                "login": "recruiter_one_hr",
                "email": "recruiter.one@example.com",
                "tz": "UTC",
                "group_ids": [
                    Command.set(
                        [
                            cls.env.ref("hr_recruitment.group_hr_recruitment_user").id,
                            cls.env.ref("hr.group_hr_user").id,
                        ]
                    )
                ],
            }
        )
        cls.recruiter_employee = cls.env["hr.employee"].create(
            {"name": "Recruiter One", "user_id": cls.recruiter_user.id}
        )
        cls.job = cls.env["hr.job"].create(
            {"name": "Python Developer", "recruiter_id": cls.recruiter_employee.id}
        )
        cls.applicant = cls.env["hr.applicant"].create(
            {
                "partner_name": "Dana Candidate",
                "email_from": "dana.candidate@example.com",
                "job_id": cls.job.id,
            }
        )

    def test_invite_code_and_link_url(self):
        self.assertTrue(self.applicant.interview_invite_code)
        self.assertTrue(self.applicant.interview_invite_url)
        self.assertIn("/appointment/interview/", self.applicant.interview_invite_url)
        self.assertIn(self.applicant.interview_invite_code, self.applicant.interview_invite_url)

    def test_schedule_interview_creates_private_type_invite_and_email(self):
        self.applicant.action_schedule_interview()
        app_type = self.applicant.interview_type_id
        self.assertTrue(app_type)
        self.assertFalse(app_type.is_published, "Interview type must stay private")
        self.assertIn(self.recruiter_user, app_type.staff_user_ids)
        invite = self.applicant.interview_invite_id
        self.assertTrue(invite)
        self.assertEqual(invite.applicant_id, self.applicant)
        self.assertEqual(invite.appointment_type_ids, app_type)
        self.assertIn("/book/", invite.book_url)
        mails = self.env["mail.message"].search(
            [("model", "=", "hr.applicant"), ("res_id", "=", self.applicant.id)]
        )
        bodies = [html2plaintext(m.body or "") for m in mails]
        self.assertTrue(
            any("Schedule my interview" in body for body in bodies),
            f"Interview link email must be posted on the applicant: {bodies}",
        )
        mail_records = self.env["mail.mail"].search(
            [("recipient_ids", "in", self.applicant.partner_id.id)]
        )
        self.assertTrue(mail_records, "The scheduling email must target the applicant")

    def test_applicant_without_email_is_rejected(self):
        applicant = self.env["hr.applicant"].create({"partner_name": "No Mail"})
        from odoo.exceptions import UserError

        with self.assertRaises(UserError):
            applicant.action_schedule_interview()

    def test_action_create_meeting_links_applicant_and_type(self):
        res = self.applicant.action_create_meeting()
        self.assertEqual(res["context"]["default_applicant_id"], self.applicant.id)
        self.assertEqual(
            res["context"]["default_appointment_type_id"], self.applicant.interview_type_id.id
        )
        self.applicant.action_schedule_interview()
        app_type = self.applicant.interview_type_id
        start = datetime.now() + timedelta(days=2)
        event = self.env["calendar.event"].create(
            {
                "name": "Dana Candidate interview",
                "start": start,
                "stop": start + timedelta(hours=1),
                "appointment_type_id": app_type.id,
                "appointment_booker_id": self.applicant.partner_id.id or self.applicant.id,
                "appointment_invite_id": self.applicant.interview_invite_id.id,
                "user_id": self.recruiter_user.id,
            }
        )
        self.assertEqual(event.interview_invite_applicant_id, self.applicant)
        self.assertEqual(event.applicant_id, self.applicant)
        for partner in self.applicant.partner_id | self.recruiter_user.partner_id:
            self.assertIn(partner, event.partner_ids)
        self.assertEqual(self.applicant.meeting_ids, event)

    def test_meetings_smart_button_states(self):
        self.applicant.action_schedule_interview()
        app_type = self.applicant.interview_type_id
        self.assertEqual(self.applicant.meeting_display_text, "No Meeting")
        future = datetime.now() + timedelta(days=2)
        event = self.env["calendar.event"].create(
            {
                "name": "Dana Candidate interview",
                "start": future,
                "stop": future + timedelta(hours=1),
                "appointment_type_id": app_type.id,
                "appointment_invite_id": self.applicant.interview_invite_id.id,
                "user_id": self.recruiter_user.id,
            }
        )
        self.applicant.invalidate_recordset(["meeting_display_text", "meeting_display_date"])
        self.assertEqual(self.applicant.meeting_display_text, "1 Meeting")
        second = self.env["calendar.event"].create(
            {
                "name": "Second interview",
                "start": future + timedelta(days=3),
                "stop": future + timedelta(days=3, hours=1),
                "appointment_type_id": app_type.id,
                "applicant_id": self.applicant.id,
                "user_id": self.recruiter_user.id,
            }
        )
        self.applicant.invalidate_recordset(["meeting_display_text", "meeting_display_date"])
        self.assertEqual(self.applicant.meeting_display_text, "Next Meeting")
        self.assertEqual(self.applicant.meeting_display_date, future.date())
        # move both meetings into the past -> Last Meeting
        past = datetime.now() - timedelta(days=5)
        event.write({"start": past, "stop": past + timedelta(hours=1)})
        second.write({"start": past + timedelta(days=1), "stop": past + timedelta(days=1, hours=1)})
        self.applicant.invalidate_recordset(["meeting_display_text", "meeting_display_date"])
        self.assertEqual(self.applicant.meeting_display_text, "Last Meeting")

    def test_views_expose_schedule_interview_action(self):
        form_arch = self.env["hr.applicant"].get_view(
            self.env.ref("hr_recruitment.hr_applicant_view_form").id, "form"
        )["arch"]
        self.assertIn("action_schedule_interview", form_arch)
        self.assertIn("interview_invite_url", form_arch)
        kanban_arch = self.env["hr.applicant"].get_view(
            self.env.ref("hr_recruitment.hr_kanban_view_applicant").id, "kanban"
        )["arch"]
        self.assertIn("action_schedule_interview", kanban_arch)
        event_arch = self.env["calendar.event"].get_view(
            self.env.ref("calendar.view_calendar_event_form").id, "form"
        )["arch"]
        self.assertIn("interview_invite_applicant_id", event_arch)


@tagged("post_install", "-at_install")
class TestAppointmentHrRecruitmentHttp(HttpCase):
    def test_self_service_scheduling_link_flow(self):
        recruiter = self.env["res.users"].create(
            {
                "name": "HTTP Recruiter",
                "login": "http_recruiter",
                "email": "http.recruiter@example.com",
                "tz": "UTC",
                "group_ids": [
                    Command.set(
                        [
                            self.env.ref("hr_recruitment.group_hr_recruitment_user").id,
                            self.env.ref("hr.group_hr_user").id,
                        ]
                    )
                ],
            }
        )
        employee = self.env["hr.employee"].create(
            {"name": "HTTP Recruiter", "user_id": recruiter.id}
        )
        job = self.env["hr.job"].create({"name": "HTTP Job", "recruiter_id": employee.id})
        applicant = self.env["hr.applicant"].create(
            {
                "partner_name": "Pat Applicant",
                "email_from": "pat.applicant@example.com",
                "job_id": job.id,
            }
        )
        applicant.action_schedule_interview()
        invite = applicant.interview_invite_id
        app_type = applicant.interview_type_id
        self.assertTrue(invite)
        self.assertTrue(app_type)

        # Public applicant opens the private interview link
        res = self.url_open(
            f"/appointment/interview/{applicant.interview_invite_code}", allow_redirects=False
        )
        self.assertIn(res.status_code, (301, 302, 303, 307, 308))
        location = res.headers.get("Location", "")
        self.assertIn("/book/", location)
        res_book = self.url_open(location, allow_redirects=True)
        self.assertEqual(res_book.status_code, 200)
        self.assertIn("Interview", res_book.text)

        # Open the scheduling page with the private invite token
        res_page = self.url_open(
            f"/appointment/{app_type.id}?invite_token={applicant.interview_invite_code}"
        )
        self.assertEqual(res_page.status_code, 200)

        # Pick an available slot through the JSON-RPC endpoint
        import json

        rpc = self.opener.post(
            f"{self.base_url()}/appointment/{app_type.id}/get_availability_data",
            data=json.dumps(
                {
                    "jsonrpc": "2.0",
                    "method": "call",
                    "params": {
                        "timezone": "UTC",
                        "invite_token": applicant.interview_invite_code,
                    },
                    "id": 1,
                }
            ),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(rpc.status_code, 200)
        avail = rpc.json().get("result") or {}
        self.assertTrue(avail.get("months"), "The private interview type must expose slots")
        chosen = None
        min_dt = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")
        for month in avail["months"]:
            for week in month["weeks"]:
                for cell in week:
                    for slot in cell["slots"]:
                        if slot["utc_datetime"] >= min_dt:
                            chosen = slot
                            break
                    if chosen:
                        break
                if chosen:
                    break
            if chosen:
                break
        self.assertIsNotNone(chosen)

        res_info = self.url_open(
            f"/appointment/{app_type.id}/info"
            f"?date_time={chosen['utc_datetime'].replace(' ', '+')}"
            f"&duration=1.0&timezone=UTC&staff_user_id={recruiter.id}"
            f"&invite_token={applicant.interview_invite_code}"
        )
        self.assertEqual(res_info.status_code, 200)
        import re

        match = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', res_info.text)
        csrf_val = match.group(1) if match else ""
        res_submit = self.url_open(
            f"/appointment/{app_type.id}/submit",
            data={
                "csrf_token": csrf_val,
                "datetime_str": chosen["utc_datetime"],
                "duration_str": "1.0",
                "timezone": "UTC",
                "staff_user_id": str(recruiter.id),
                "invite_token": applicant.interview_invite_code,
                "name": "Pat Applicant",
                "email": "pat.applicant@example.com",
            },
            allow_redirects=True,
        )
        self.assertEqual(res_submit.status_code, 200)
        event = self.env["calendar.event"].search(
            [("appointment_type_id", "=", app_type.id), ("appointment_invite_id", "=", invite.id)],
            limit=1,
        )
        self.assertTrue(event, "Booking via the private link must create an interview meeting")
        self.assertEqual(event.interview_invite_applicant_id, applicant)
        self.assertEqual(event.applicant_id, applicant)
        self.assertIn(applicant.partner_id, event.partner_ids)
        self.assertIn(recruiter.partner_id, event.partner_ids)
        self.assertEqual(applicant.meeting_ids, event)
        self.assertIn(event, applicant.meeting_ids)
