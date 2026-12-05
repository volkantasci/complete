# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, timedelta

from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestAppointmentLifecycleAndInvites(TransactionCase):
    def test_A4_auto_confirm_threshold_lifecycle_and_feedback_cron(self):
        """A4: 80% auto-confirm threshold, Checked-In feedback cron, Cancelled <-> active=False."""
        Resource = self.env["appointment.resource"]
        r1 = Resource.create(
            {"name": "Seat Bay 1", "capacity": 5, "sequence": 1, "shareable": True}
        )
        r2 = Resource.create(
            {"name": "Seat Bay 2", "capacity": 5, "sequence": 2, "shareable": True}
        )
        feedback_tpl = self.env.ref("appointment.appointment_feedback_mail_template")

        app_type = self.env["appointment.type"].create(
            {
                "name": "Workshop A4",
                "appointment_duration": 1.0,
                "slot_creation_interval": 1.0,
                "appointment_tz": "UTC",
                "schedule_based_on": "resources",
                "resource_ids": [(6, 0, [r1.id, r2.id])],
                "manage_capacity": True,
                "auto_confirm": True,
                "manual_confirmation_percentage": 0.8,
                "feedback_mail_template_id": feedback_tpl.id,
            }
        )
        self.assertEqual(app_type.resource_total_capacity, 10)

        slot_start = datetime.now() + timedelta(days=2)
        slot_stop = slot_start + timedelta(hours=1)
        customer = self.env["res.partner"].create(
            {
                "name": "Feedback Booker",
                "email": "feedback.booker@example.com",
            }
        )

        # Booking 8 / 10 (80%) -> auto-confirmed ('booked')
        st1 = app_type._get_default_appointment_status(slot_start, slot_stop, asked_capacity=8)
        self.assertEqual(st1, "booked")
        self.env["calendar.event"].create(
            {
                "name": "Group of 8",
                "appointment_type_id": app_type.id,
                "appointment_status": st1,
                "appointment_booker_id": customer.id,
                "partner_ids": [(6, 0, [customer.id])],
                "start": slot_start,
                "stop": slot_stop,
                "booking_line_ids": [
                    (0, 0, {"appointment_resource_id": r1.id, "capacity_reserved": 5}),
                    (0, 0, {"appointment_resource_id": r2.id, "capacity_reserved": 3}),
                ],
            }
        )

        # Next booking of 1 seat pushes usage to 9 / 10 (90% > 80%) -> 'request'
        st2 = app_type._get_default_appointment_status(slot_start, slot_stop, asked_capacity=1)
        self.assertEqual(st2, "request")
        ev2 = self.env["calendar.event"].create(
            {
                "name": "Late Seat",
                "appointment_type_id": app_type.id,
                "appointment_status": st2,
                "appointment_booker_id": customer.id,
                "partner_ids": [(6, 0, [customer.id])],
                "start": slot_start,
                "stop": slot_stop,
                "booking_line_ids": [
                    (0, 0, {"appointment_resource_id": r2.id, "capacity_reserved": 1}),
                ],
            }
        )
        # Request still reserves capacity on r2 (3 + 1 = 4 used, 1 remaining)
        rem_before = app_type._get_resources_remaining_capacity(r2, slot_start, slot_stop)
        self.assertEqual(rem_before[r2.id], 1)

        # Cancel ev2 -> active=False and frees capacity immediately
        ev2.action_set_appointment_cancelled()
        self.assertFalse(ev2.active)
        self.assertEqual(ev2.appointment_status, "cancelled")
        rem_after = app_type._get_resources_remaining_capacity(r2, slot_start, slot_stop)
        self.assertEqual(rem_after[r2.id], 2)

        # Past event checked-in -> flags feedback mail, cron dispatches & clears flag
        past_start = datetime.now() - timedelta(days=2)
        past_stop = past_start + timedelta(hours=1)
        ev_past = self.env["calendar.event"].create(
            {
                "name": "Past Attended",
                "appointment_type_id": app_type.id,
                "appointment_status": "booked",
                "appointment_booker_id": customer.id,
                "partner_ids": [(6, 0, [customer.id])],
                "start": past_start,
                "stop": past_stop,
            }
        )
        ev_past.action_set_appointment_attended()
        self.assertTrue(ev_past.require_appointment_feedback_mail)

        self.env["calendar.event"]._cron_send_feedback_emails()
        self.assertFalse(ev_past.require_appointment_feedback_mail)
        self.assertTrue(
            self.env["rating.rating"].search(
                [("res_model", "=", "calendar.event"), ("res_id", "=", ev_past.id)]
            )
        )

    def test_A5_invite_short_code_validation_and_reuse(self):
        """A5 (model layer): short_code validation, duplicate prevention, identical_config reuse."""
        app_type = self.env["appointment.type"].create(
            {
                "name": "Private Review A5",
                "is_published": False,
                "staff_user_ids": [(6, 0, [self.env.user.id])],
            }
        )
        Invite = self.env["appointment.invite"]
        inv1 = Invite.create(
            {
                "short_code": "valid_code-1",
                "appointment_type_ids": [(6, 0, [app_type.id])],
                "staff_user_ids": [(6, 0, [self.env.user.id])],
            }
        )
        # Re-creating identical config without custom short_code reuses inv1
        inv2 = Invite.create(
            {
                "appointment_type_ids": [(6, 0, [app_type.id])],
                "staff_user_ids": [(6, 0, [self.env.user.id])],
            }
        )
        self.assertEqual(inv1.id, inv2.id)

        # Invalid characters rejected
        with self.assertRaises(ValidationError):
            Invite.create(
                {
                    "short_code": "bad code/with spaces!",
                    "appointment_type_ids": [(6, 0, [app_type.id])],
                }
            )

        # Duplicate short_code triggers warning flag
        other = self.env["appointment.type"].create({"name": "Other A5"})
        draft = Invite.new(
            {
                "short_code": "valid_code-1",
                "appointment_type_ids": [(6, 0, [other.id])],
            }
        )
        draft._compute_short_code_warnings()
        self.assertTrue(draft.short_code_unique_warning)
        self.assertTrue(draft.disable_save_button)

    def test_A7_dynamic_window_actions_include_explicit_views(self):
        """A7: Template picker and overview Share actions must expose explicit views lists."""
        AppointmentType = self.env["appointment.type"]
        app_type = AppointmentType.create({"name": "Action Check A7"})
        for key in ("meeting", "video_call", "table_booking", "book_resource", "scratch"):
            action = AppointmentType.action_setup_appointment_type_template(key)
            self.assertEqual(action["type"], "ir.actions.act_window")
            self.assertTrue(action.get("views"), f"Missing views list for template '{key}'")
            self.assertEqual(action["views"][0][1], "form")

        share_action = app_type.action_share_invite()
        self.assertEqual(share_action["type"], "ir.actions.act_window")
        self.assertTrue(share_action.get("views"))
        self.assertEqual(share_action["views"][0][1], "form")

        for method_name in (
            "action_open_form",
            "action_appointment_leaves",
            "action_view_shared_links",
            "action_view_resources",
        ):
            act = getattr(app_type, method_name)()
            self.assertTrue(act.get("views"), f"Missing views list on {method_name}")
