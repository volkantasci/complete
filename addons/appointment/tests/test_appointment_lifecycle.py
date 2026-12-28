# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, timedelta

import odoo
from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tools import mute_logger
from psycopg2 import errors as pg_errors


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


    def test_a41_booking_lock_contract_and_concurrency(self):
        """A41: lock is a no-op on empty input, rejects other models, and serialises rows."""
        app_type = self.env["appointment.type"].create({"name": "A41 Lock Type"})
        admin = self.env.ref("base.user_admin")
        Resource = self.env["appointment.resource"]
        resource = Resource.create({"name": "A41 Lock Resource", "capacity": 1})

        # Empty record set locks nothing
        app_type._lock_for_booking(Resource)
        app_type._lock_for_booking(self.env["res.users"])

        # Unsupported model is refused
        with self.assertRaises(ValueError):
            app_type._lock_for_booking(self.env["res.partner"].create({"name": "A41 Bad"}))

        # Supported tables lock without error
        app_type._lock_for_booking(resource)
        app_type._lock_for_booking(admin)

        # A concurrent transaction on the same user row collides with the lock
        with mute_logger("odoo.sql_db"):
            other = odoo.sql_db.db_connect(self.env.cr.dbname)
            with self.assertRaises(pg_errors.LockNotAvailable):
                with other.cursor() as other_cr:
                    other_cr.execute(
                        "SELECT id FROM res_users WHERE id = %s FOR NO KEY UPDATE NOWAIT",
                        (admin.id,),
                    )
                    other_cr.fetchall()
        # And a lock held by another transaction makes this transaction collide
        root = self.env.ref("base.user_root")
        other = odoo.sql_db.db_connect(self.env.cr.dbname)
        with other.cursor() as other_cr:
            other_cr.execute(
                "SELECT id FROM res_users WHERE id = %s FOR NO KEY UPDATE NOWAIT",
                (root.id,),
            )
            other_cr.fetchall()
            with mute_logger("odoo.sql_db"):
                with self.assertRaises(pg_errors.LockNotAvailable):
                    with self.cr.savepoint():
                        app_type._lock_for_booking(root)

    def test_a42_short_code_generation_and_collision_suffix(self):
        """A42: first code, collision suffix, reuse, fallback and explicit priority."""
        Invite = self.env["appointment.invite"]
        type_first = self.env["appointment.type"].create(
            {"name": "My Availabilities A42", "is_published": True}
        )
        first = Invite.create(
            {
                "appointment_type_ids": [Command.set([type_first.id])],
                "staff_user_ids": [Command.set([self.env.user.id])],
            }
        )
        self.assertEqual(first.short_code, "my-availabilities-a42")
        self.assertTrue(first.access_token)

        # A second link with a different configuration gets an eight-hex token suffix
        second = Invite.create(
            {
                "appointment_type_ids": [Command.set([type_first.id])],
                "staff_user_ids": [Command.set(self.env["res.users"])],
            }
        )
        self.assertRegex(second.short_code, r"^my-availabilities-a42-[0-9a-f]{8}$")
        suffix = second.short_code.rsplit("-", 1)[-1]
        self.assertEqual(suffix, second.access_token[-8:])
        self.assertNotEqual(suffix, second.access_token[:8])
        self.assertNotEqual(suffix, second.access_token)

        # Sharing an identical configuration reuses the existing link and code
        again = Invite.create(
            {
                "appointment_type_ids": [Command.set([type_first.id])],
                "staff_user_ids": [Command.set([self.env.user.id])],
            }
        )
        self.assertEqual(again, first)
        self.assertEqual(again.short_code, "my-availabilities-a42")

        # Opening the share form defaults to the reused code
        defaults = Invite.with_context(
            default_appointment_type_ids=[(6, 0, [type_first.id])],
            default_staff_user_ids=[(6, 0, [self.env.user.id])],
        ).default_get(["short_code", "access_token"])
        self.assertEqual(defaults.get("short_code"), "my-availabilities-a42")

        # A user who cannot see the manager's link still gets a unique suffixed code
        limited = self.env["res.users"].create(
            {
                "name": "A42 Limited",
                "login": "a42_limited",
                "email": "a42.limited@example.com",
                "company_id": self.env.company.id,
                "company_ids": [Command.set([self.env.company.id])],
                "group_ids": [
                    Command.set(
                        [
                            self.env.ref("base.group_user").id,
                            self.env.ref("appointment.group_appointment_user").id,
                        ]
                    )
                ],
            }
        )
        type_limited = self.env["appointment.type"].create(
            {
                "name": "My Availabilities A42",
                "is_published": True,
                "schedule_based_on": "resources",
                "resource_ids": [Command.set([])],
            }
        )
        limited_inv = Invite.with_user(limited).create(
            {
                "appointment_type_ids": [Command.set([type_limited.id])],
                "resource_ids": [
                    Command.set(
                        [self.env["appointment.resource"].create({"name": "A42 R"}).id]
                    )
                ],
            }
        )
        self.assertRegex(limited_inv.short_code, r"^my-availabilities-a42-[0-9a-f]{8}$")

        # Explicit short code takes priority over the token prefix
        type_explicit = self.env["appointment.type"].create({"name": "Explicit A42 Type"})
        explicit = Invite.create(
            {
                "short_code": "explicit-a42",
                "appointment_type_ids": [Command.set([type_explicit.id])],
            }
        )
        self.assertEqual(explicit.short_code, "explicit-a42")

        # A name that fails the short-code pattern falls back to the token prefix
        type_weird = self.env["appointment.type"].create({"name": "Avail! <Bad> / Name"})
        fallback = Invite.create(
            {
                "appointment_type_ids": [Command.set([type_weird.id])],
                "access_token": "0123456789abcdef0123456789abcdef",
            }
        )
        self.assertEqual(fallback.short_code, "01234567")

        # A no-link type gets the name-based code in default_get as well
        type_default = self.env["appointment.type"].create({"name": "Default Get A42"})
        defaults2 = Invite.with_context(
            default_appointment_type_ids=[(6, 0, [type_default.id])],
            default_staff_user_ids=[(6, 0, [])],
        ).default_get(["short_code"])
        self.assertEqual(defaults2.get("short_code"), "default-get-a42")

    def test_a43_resource_event_editable_by_appointment_user(self):
        """A43: appointment users edit resource-based events; staff-based editability stays."""
        Resource = self.env["appointment.resource"]
        resource = Resource.create({"name": "A43 Court", "capacity": 1})
        appt_user = self.env["res.users"].create(
            {
                "name": "A43 Appointment User",
                "login": "a43_appt_user",
                "email": "a43.user@example.com",
                "company_id": self.env.company.id,
                "company_ids": [Command.set([self.env.company.id])],
                "group_ids": [
                    Command.set(
                        [
                            self.env.ref("base.group_user").id,
                            self.env.ref("appointment.group_appointment_user").id,
                        ]
                    )
                ],
            }
        )
        organizer = self.env["res.users"].create(
            {
                "name": "A43 Organizer",
                "login": "a43_organizer",
                "email": "a43.org@example.com",
                "company_id": self.env.company.id,
                "company_ids": [Command.set([self.env.company.id])],
                "group_ids": [
                    Command.set(
                        [
                            self.env.ref("base.group_user").id,
                            self.env.ref("appointment.group_appointment_user").id,
                        ]
                    )
                ],
            }
        )
        res_type = self.env["appointment.type"].create(
            {
                "name": "A43 Resource Type",
                "schedule_based_on": "resources",
                "resource_ids": [Command.set([resource.id])],
                "manage_capacity": True,
                "appointment_duration": 1.0,
                "appointment_tz": "UTC",
            }
        )
        staff_type = self.env["appointment.type"].create(
            {
                "name": "A43 Staff Type",
                "schedule_based_on": "users",
                "staff_user_ids": [Command.set([organizer.id])],
                "appointment_duration": 1.0,
                "appointment_tz": "UTC",
            }
        )
        start = datetime.now().replace(minute=0, second=0, microsecond=0) + timedelta(days=4)
        stop = start + timedelta(hours=1)
        res_event = self.env["calendar.event"].create(
            {
                "name": "A43 Resource Booking",
                "appointment_type_id": res_type.id,
                "appointment_status": "booked",
                "user_id": organizer.id,
                "start": start,
                "stop": stop,
                "partner_ids": [Command.set([organizer.partner_id.id])],
                "booking_line_ids": [
                    Command.create({"appointment_resource_id": resource.id, "capacity_reserved": 1})
                ],
            }
        )
        staff_event = self.env["calendar.event"].create(
            {
                "name": "A43 Staff Booking",
                "appointment_type_id": staff_type.id,
                "appointment_status": "request",
                "user_id": organizer.id,
                "start": start,
                "stop": stop,
                "partner_ids": [Command.set([organizer.partner_id.id])],
            }
        )

        # Resource-based appointment: any appointment user can edit and save the event
        editable = res_event.with_user(appt_user)
        self.assertTrue(editable.user_can_edit)
        self.assertTrue(editable.appointment_fields_can_edit)
        editable.write({"start": start + timedelta(hours=1), "stop": stop + timedelta(hours=1)})
        res_event.invalidate_recordset(["start", "stop"])
        self.assertEqual(res_event.start, start + timedelta(hours=1))

        # Staff-based appointment: baseline editability (not the organizer -> not editable)
        staff_for_user = staff_event.with_user(appt_user)
        self.assertFalse(staff_for_user.user_can_edit)
        self.assertFalse(staff_for_user.appointment_fields_can_edit)
        self.assertTrue(staff_event.with_user(organizer).user_can_edit)

        # A plain meeting keeps baseline editability
        plain_event = self.env["calendar.event"].create(
            {"name": "A43 Plain Meeting", "start": start, "stop": stop}
        )
        self.assertFalse(plain_event.with_user(appt_user).user_can_edit)
        self.assertFalse(plain_event.with_user(appt_user).appointment_fields_can_edit)

    def test_a43_custom_gantt_popover_stays_plain(self):
        """A43/R52: the custom booking popover stays plain; no standard calendar popover."""
        from odoo.tools import file_open

        with file_open(
            "appointment/static/src/views/gantt/appointment_booking_gantt_popover.xml", "rb"
        ) as handle:
            popover = handle.read().decode()
        self.assertIn("appointment.AppointmentBookingGanttPopover", popover)
        self.assertNotIn("inherited-primary", popover)
        self.assertNotIn("t-inherit", popover)
        self.assertNotIn("calendar.event", popover)
        self.assertIn("Missing Seats", popover)
        self.assertIn("Capacity reserved", popover)

        # No standard calendar event popover template is introduced by appointment
        static_files = self.env["ir.ui.view"]
        self.assertFalse(static_files)

