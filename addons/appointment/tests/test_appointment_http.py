# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import json
from datetime import datetime, timedelta

from odoo.tests import HttpCase, tagged


@tagged("post_install", "-at_install")
class TestAppointmentHttpFlow(HttpCase):
    def setUp(self):
        super().setUp()
        self.staff_1 = self.env["res.users"].create(
            {
                "name": "Doctor One",
                "login": "doc_one_http",
                "email": "doc1@example.com",
                "tz": "UTC",
                "group_ids": [(6, 0, [self.env.ref("appointment.group_appointment_user").id])],
            }
        )
        self.staff_2 = self.env["res.users"].create(
            {
                "name": "Doctor Two",
                "login": "doc_two_http",
                "email": "doc2@example.com",
                "tz": "UTC",
                "group_ids": [(6, 0, [self.env.ref("appointment.group_appointment_user").id])],
            }
        )
        self.q_reason = self.env["appointment.question"].create(
            {
                "name": "Visit Purpose",
                "question_type": "select",
                "question_required": True,
                "answer_ids": [
                    (0, 0, {"name": "Checkup"}),
                    (0, 0, {"name": "Follow-up"}),
                ],
            }
        )
        self.pub_type = self.env["appointment.type"].create(
            {
                "name": "Public Clinic HTTP",
                "appointment_duration": 0.5,
                "slot_creation_interval": 0.5,
                "min_schedule_hours": 0.0,
                "min_cancellation_hours": 2.0,
                "max_schedule_days": 14,
                "appointment_tz": "UTC",
                "schedule_based_on": "users",
                "staff_user_ids": [(6, 0, [self.staff_1.id])],
                "allow_guests": True,
                "auto_confirm": True,
                "is_published": True,
                "question_ids": [(6, 0, [self.q_reason.id])],
                "slot_ids": [
                    (5, 0, 0),
                    *[
                        (0, 0, {"weekday": str(d), "start_hour": 8.0, "end_hour": 20.0})
                        for d in range(1, 8)
                    ],
                ],
            }
        )
        self.priv_type = self.env["appointment.type"].create(
            {
                "name": "Private Boardroom HTTP",
                "appointment_duration": 1.0,
                "slot_creation_interval": 1.0,
                "min_schedule_hours": 0.0,
                "max_schedule_days": 7,
                "appointment_tz": "UTC",
                "schedule_based_on": "users",
                "staff_user_ids": [(6, 0, [self.staff_1.id, self.staff_2.id])],
                "is_published": False,
                "slot_ids": [
                    (5, 0, 0),
                    *[
                        (0, 0, {"weekday": str(d), "start_hour": 8.0, "end_hour": 20.0})
                        for d in range(1, 8)
                    ],
                ],
            }
        )

    def test_A5_unpublished_access_invite_and_tampering(self):
        """A5 (HTTP): Unpublished denied; /book/<short_code> works; tampered filter -> 403."""
        # Public visitor denied on unpublished type
        resp_denied = self.url_open(f"/appointment/{self.priv_type.id}")
        self.assertEqual(resp_denied.status_code, 403)

        # Create scoped share link for staff_1 only
        invite = self.env["appointment.invite"].create(
            {
                "short_code": "priv-doc1",
                "appointment_type_ids": [(6, 0, [self.priv_type.id])],
                "staff_user_ids": [(6, 0, [self.staff_1.id])],
            }
        )
        resp_book = self.url_open("/book/priv-doc1", allow_redirects=True)
        self.assertEqual(resp_book.status_code, 200)
        self.assertIn("Private Boardroom HTTP", resp_book.text)

        # Tampering with filter_staff_user_ids to request staff_2 -> 403 Forbidden
        tampered_url = (
            f"/appointment/{self.priv_type.id}"
            f"?invite_token={invite.access_token}&filter_staff_user_ids=[{self.staff_2.id}]"
        )
        resp_tamper = self.url_open(tampered_url)
        self.assertEqual(resp_tamper.status_code, 403)

    def test_A10_public_booking_reschedule_cancel_cutoff_and_portal(self):
        """A10 (HTTP): Directory -> Step 1 -> 2 -> Submit -> 3 -> Reschedule -> Cutoff -> Portal."""
        # 1. Public directory lists published type
        res_dir = self.url_open("/appointment")
        self.assertEqual(res_dir.status_code, 200)
        self.assertIn("Public Clinic HTTP", res_dir.text)
        self.assertNotIn("Private Boardroom HTTP", res_dir.text)

        # 2. Step 1 page + JSON-RPC availability
        res_step1 = self.url_open(f"/appointment/{self.pub_type.id}")
        self.assertEqual(res_step1.status_code, 200)

        rpc_resp = self.opener.post(
            f"{self.base_url()}/appointment/{self.pub_type.id}/get_availability_data",
            data=json.dumps(
                {"jsonrpc": "2.0", "method": "call", "params": {"timezone": "UTC"}, "id": 1}
            ),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(rpc_resp.status_code, 200)
        avail = rpc_resp.json()["result"]
        self.assertTrue(avail["months"])

        # Pick a slot at least 2 days in the future so reschedule/cancel is outside 2h cutoff
        chosen_slot = None
        second_slot = None
        min_dt_str = (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%d %H:%M:%S")
        for m in avail["months"]:
            for wk in m["weeks"]:
                for cell in wk:
                    for sl in cell["slots"]:
                        if sl["utc_datetime"] >= min_dt_str:
                            if not chosen_slot:
                                chosen_slot = sl
                            elif (
                                not second_slot
                                and sl["utc_datetime"] != chosen_slot["utc_datetime"]
                            ):
                                second_slot = sl
                                break
        self.assertIsNotNone(chosen_slot)
        self.assertIsNotNone(second_slot)

        # 3. Step 2 info page
        info_url = (
            f"/appointment/{self.pub_type.id}/info"
            f"?date_time={chosen_slot['utc_datetime'].replace(' ', '+')}"
            f"&duration=0.5&timezone=UTC&staff_user_id={self.staff_1.id}"
        )
        res_step2 = self.url_open(info_url)
        self.assertEqual(res_step2.status_code, 200)
        self.assertIn("Your details", res_step2.text)

        # Extract CSRF token from form
        csrf = (
            self.env["ir.http"]._generate_csrf_token()
            if hasattr(self.env["ir.http"], "_generate_csrf_token")
            else None
        )
        import re

        m_csrf = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', res_step2.text)
        csrf_val = m_csrf.group(1) if m_csrf else (csrf or "")

        # 4. Submit Step 2 -> creates meeting and redirects to /calendar/view/<token>
        ans_id = self.q_reason.answer_ids[0].id
        # A staff user outside the appointment type is rejected before the lock.
        res_outside = self.url_open(
            f"/appointment/{self.pub_type.id}/submit",
            data={
                "csrf_token": csrf_val,
                "datetime_str": chosen_slot["utc_datetime"],
                "duration_str": "0.5",
                "timezone": "UTC",
                "staff_user_id": str(self.staff_2.id),
                "name": "Outside Visitor",
                "email": "outside.visitor@example.com",
                f"question_{self.q_reason.id}": str(ans_id),
            },
            allow_redirects=False,
        )
        self.assertEqual(res_outside.status_code, 303)
        self.assertIn("failed-staff-user", res_outside.headers.get("Location", ""))
        self.assertFalse(
            self.env["calendar.event"].search([("name", "ilike", "Outside Visitor")])
        )
        res_sub = self.url_open(
            f"/appointment/{self.pub_type.id}/submit",
            data={
                "csrf_token": csrf_val,
                "datetime_str": chosen_slot["utc_datetime"],
                "duration_str": "0.5",
                "timezone": "UTC",
                "staff_user_id": str(self.staff_1.id),
                "name": "Clara Visitor",
                "email": "clara.visitor@example.com",
                f"question_{self.q_reason.id}": str(ans_id),
                "email_lst": "guest.one@example.com",
            },
            allow_redirects=True,
        )
        self.assertEqual(res_sub.status_code, 200)
        self.assertIn("Confirmed!", res_sub.text)
        self.assertIn("Clara Visitor", res_sub.text)

        event = self.env["calendar.event"].search([("name", "ilike", "Clara Visitor")], limit=1)
        self.assertTrue(event)
        self.assertEqual(event.appointment_status, "booked")
        self.assertEqual(len(event.appointment_answer_input_ids), 1)

        # 5. Race-condition double booking -> redirects back with state=failed-staff-user
        res_dup = self.url_open(
            f"/appointment/{self.pub_type.id}/submit",
            data={
                "csrf_token": csrf_val,
                "datetime_str": chosen_slot["utc_datetime"],
                "duration_str": "0.5",
                "timezone": "UTC",
                "staff_user_id": str(self.staff_1.id),
                "name": "Second Visitor",
                "email": "second@example.com",
            },
            allow_redirects=False,
        )
        self.assertEqual(res_dup.status_code, 303)
        self.assertIn("failed-staff-user", res_dup.headers.get("Location", ""))

        # 6. Reschedule updates existing meeting in place
        res_resched = self.url_open(
            f"/appointment/{self.pub_type.id}/submit_reschedule",
            data={
                "csrf_token": csrf_val,
                "reschedule_token": event.access_token,
                "datetime_str": second_slot["utc_datetime"],
                "duration_str": "0.5",
                "timezone": "UTC",
                "staff_user_id": str(self.staff_1.id),
            },
            allow_redirects=True,
        )
        self.assertEqual(res_resched.status_code, 200)
        self.assertIn("updated to the new time", res_resched.text)
        event.invalidate_recordset()
        self.assertEqual(event.start.strftime("%Y-%m-%d %H:%M:%S"), second_slot["utc_datetime"])

        # 7. Cancel cutoff enforcement when event is inside min_cancellation_hours (2h)
        event.sudo().write(
            {
                "start": datetime.now() + timedelta(minutes=30),
                "stop": datetime.now() + timedelta(minutes=60),
            }
        )
        res_cutoff = self.url_open(
            f"/calendar/{event.access_token}/cancel",
            data={"csrf_token": csrf_val},
            allow_redirects=True,
        )
        self.assertEqual(res_cutoff.status_code, 200)
        self.assertIn("Too close to start time", res_cutoff.text)
        self.assertTrue(event.active)

        # 8. Customer Portal /my/appointments
        portal_user = self.env["res.users"].create(
            {
                "name": "Portal Booker",
                "login": "portal_booker_a10",
                "password": "portal_booker_a10",
                "email": "portal.booker@example.com",
                "group_ids": [(6, 0, [self.env.ref("base.group_portal").id])],
            }
        )
        self.env["calendar.event"].create(
            {
                "name": "Portal Meeting A10",
                "appointment_type_id": self.pub_type.id,
                "appointment_status": "booked",
                "user_id": self.staff_1.id,
                "appointment_booker_id": portal_user.partner_id.id,
                "partner_ids": [(6, 0, [self.staff_1.partner_id.id, portal_user.partner_id.id])],
                "start": datetime.now() + timedelta(days=3),
                "stop": datetime.now() + timedelta(days=3, minutes=30),
            }
        )
        self.authenticate("portal_booker_a10", "portal_booker_a10")
        res_portal = self.url_open("/my/appointments")
        self.assertEqual(res_portal.status_code, 200)
        self.assertIn("Portal Meeting A10", res_portal.text)
