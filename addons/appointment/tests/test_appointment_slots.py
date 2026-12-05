# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, timedelta

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestAppointmentSlots(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.staff_a = cls.env["res.users"].create(
            {
                "name": "Staff Alpha",
                "login": "staff_alpha_appt",
                "email": "staff.alpha@example.com",
                "tz": "Europe/Brussels",
                "group_ids": [(6, 0, [cls.env.ref("appointment.group_appointment_user").id])],
            }
        )
        cls.staff_b = cls.env["res.users"].create(
            {
                "name": "Staff Beta",
                "login": "staff_beta_appt",
                "email": "staff.beta@example.com",
                "tz": "Europe/Brussels",
                "group_ids": [(6, 0, [cls.env.ref("appointment.group_appointment_user").id])],
            }
        )

    def _flatten_slots(self, months):
        out = []
        for m in months:
            for wk in m["weeks"]:
                for cell in wk:
                    out.extend(cell["slots"])
        return out

    def test_A1_slot_generation_timezone_and_exclusions(self):
        """A1: Weekly slots, Brussels -> New York conversion, busy/all-day/closing exclusions."""
        app_type = self.env["appointment.type"].create(
            {
                "name": "Consultation A1",
                "appointment_duration": 0.5,
                "slot_creation_interval": 0.5,
                "min_schedule_hours": 1.0,
                "max_schedule_days": 15,
                "appointment_tz": "Europe/Brussels",
                "schedule_based_on": "users",
                "staff_user_ids": [(6, 0, [self.staff_a.id])],
            }
        )
        # Reference: Monday 2026-11-09 08:30 UTC (= 09:30 Brussels CET, UTC+1)
        ref_utc = datetime(2026, 11, 9, 8, 30, 0)

        # Busy meeting overlapping 10:00-10:30 UTC (= 11:00-11:30 Brussels) on Mon Nov 9
        self.env["calendar.event"].create(
            {
                "name": "Busy Block",
                "start": datetime(2026, 11, 9, 10, 0, 0),
                "stop": datetime(2026, 11, 9, 10, 30, 0),
                "partner_ids": [(6, 0, [self.staff_a.partner_id.id])],
                "show_as": "busy",
            }
        )
        # All-day event on Tuesday 2026-11-10
        self.env["calendar.event"].create(
            {
                "name": "All Day Conference",
                "allday": True,
                "start_date": datetime(2026, 11, 10).date(),
                "stop_date": datetime(2026, 11, 10).date(),
                "start": datetime(2026, 11, 10, 8, 0, 0),
                "stop": datetime(2026, 11, 10, 18, 0, 0),
                "partner_ids": [(6, 0, [self.staff_a.partner_id.id])],
                "show_as": "busy",
            }
        )
        # Closing Day on Wednesday 2026-11-11
        self.env["appointment.leave"].create(
            {
                "leave_type": "users",
                "leave_reason": "Training Day",
                "date_from": datetime(2026, 11, 11, 0, 0, 0),
                "date_to": datetime(2026, 11, 11, 23, 59, 59),
                "user_ids": [(6, 0, [self.staff_a.id])],
            }
        )

        months = app_type._get_appointment_slots("America/New_York", reference_date=ref_utc)
        slots = self._flatten_slots(months)
        self.assertTrue(slots, "Expected available slots to be returned")

        utc_starts = {s["utc_datetime"] for s in slots}
        # Min notice 1h after 08:30 UTC -> 09:00 UTC excluded, 09:30 UTC included
        self.assertNotIn("2026-11-09 09:00:00", utc_starts)
        self.assertIn("2026-11-09 09:30:00", utc_starts)
        # Busy meeting 10:00 UTC excluded
        self.assertNotIn("2026-11-09 10:00:00", utc_starts)
        # All-day event Tuesday Nov 10 excluded
        self.assertFalse(any(s["utc_datetime"].startswith("2026-11-10") for s in slots))
        # Closing Day Wednesday Nov 11 excluded
        self.assertFalse(any(s["utc_datetime"].startswith("2026-11-11") for s in slots))
        # Thu Nov 12 converted to America/New_York (EST UTC-5: 08:00 UTC = 03:00 AM EST)
        nov12_first = [s for s in slots if s["utc_datetime"] == "2026-11-12 08:00:00"]
        self.assertEqual(len(nov12_first), 1)
        self.assertEqual(nov12_first[0]["datetime"], "2026-11-12 03:00:00")
        # Max schedule window 15 days -> nothing beyond Nov 24
        self.assertFalse(any(s["utc_datetime"] > "2026-11-25 00:00:00" for s in slots))

    def test_A2_staff_assignment_and_simultaneous_capacity(self):
        """A2: Staff auto/manual assignment, max_bookings=1 vs manage_capacity user_capacity=4."""
        app_type = self.env["appointment.type"].create(
            {
                "name": "Team Session A2",
                "appointment_duration": 1.0,
                "slot_creation_interval": 1.0,
                "min_schedule_hours": 0.0,
                "max_schedule_days": 5,
                "appointment_tz": "UTC",
                "schedule_based_on": "users",
                "staff_user_ids": [(6, 0, [self.staff_a.id, self.staff_b.id])],
                "manage_capacity": False,
                "max_bookings": 1,
            }
        )
        ref_utc = datetime(2026, 11, 9, 8, 0, 0)
        slot_start = datetime(2026, 11, 9, 9, 0, 0)
        slot_stop = slot_start + timedelta(hours=1)

        # Book slot with staff_a -> staff_a removed from slot, staff_b remains available
        self.env["calendar.event"].create(
            {
                "name": "Booking 1",
                "appointment_type_id": app_type.id,
                "appointment_status": "booked",
                "user_id": self.staff_a.id,
                "partner_ids": [(6, 0, [self.staff_a.partner_id.id])],
                "start": slot_start,
                "stop": slot_stop,
                "booking_line_ids": [(0, 0, {"capacity_reserved": 1})],
            }
        )
        slots = self._flatten_slots(app_type._get_appointment_slots("UTC", reference_date=ref_utc))
        target = [s for s in slots if s["utc_datetime"] == "2026-11-09 09:00:00"][0]
        avail_ids = {u["id"] for u in target["available_staff_users"]}
        self.assertNotIn(self.staff_a.id, avail_ids)
        self.assertIn(self.staff_b.id, avail_ids)

        # Enable Group Bookings with user_capacity = 4
        app_type.write({"manage_capacity": True, "user_capacity": 4})
        # staff_a has 1 used -> 3 remaining, so capacity 3 succeeds, capacity 4 fails
        self.assertTrue(
            app_type._slot_availability_is_user_available(
                self.staff_a, slot_start, slot_stop, asked_capacity=3
            )
        )
        self.assertFalse(
            app_type._slot_availability_is_user_available(
                self.staff_a, slot_start, slot_stop, asked_capacity=4
            )
        )

        # Add booking of 3 more seats on staff_a -> total 4 -> full
        self.env["calendar.event"].create(
            {
                "name": "Booking 2",
                "appointment_type_id": app_type.id,
                "appointment_status": "booked",
                "user_id": self.staff_a.id,
                "partner_ids": [(6, 0, [self.staff_a.partner_id.id])],
                "start": slot_start,
                "stop": slot_stop,
                "booking_line_ids": [(0, 0, {"capacity_reserved": 3})],
            }
        )
        self.assertFalse(
            app_type._slot_availability_is_user_available(
                self.staff_a, slot_start, slot_stop, asked_capacity=1
            )
        )

        # Unrelated busy meeting on staff_b blocks staff_b completely even with user_capacity=4
        self.env["calendar.event"].create(
            {
                "name": "Private Dentist",
                "partner_ids": [(6, 0, [self.staff_b.partner_id.id])],
                "start": slot_start,
                "stop": slot_stop,
                "show_as": "busy",
            }
        )
        self.assertFalse(
            app_type._slot_availability_is_user_available(
                self.staff_b, slot_start, slot_stop, asked_capacity=1
            )
        )
