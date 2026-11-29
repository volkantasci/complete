# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestCompleteRoom(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.office = cls.env["complete.room.office"].create(
            {"name": "Istanbul HQ", "code": "IST-HQ", "address_note": "Floor 5"}
        )
        cls.room = cls.env["complete.room.space"].create(
            {
                "name": "Bosphorus Boardroom",
                "code": "BOS-01",
                "office_id": cls.office.id,
                "capacity": 12,
                "amenity_ids": [(4, cls.env.ref("complete_room.amenity_video").id)],
            }
        )

    def test_booking_conflict_and_calendar_sync(self):
        base = fields.Datetime.now() + timedelta(hours=2)
        b1 = self.env["complete.room.booking"].create(
            {
                "title": "Architecture Review",
                "room_id": self.room.id,
                "start_datetime": base,
                "end_datetime": base + timedelta(hours=1),
            }
        )
        self.assertEqual(b1.duration_minutes, 60)
        self.assertTrue(b1.calendar_event_id)
        self.assertIn("Bosphorus Boardroom", b1.calendar_event_id.name)

        # Overlapping slot is blocked
        with self.assertRaises(ValidationError):
            self.env["complete.room.booking"].create(
                {
                    "title": "Conflicting Standup",
                    "room_id": self.room.id,
                    "start_datetime": base + timedelta(minutes=30),
                    "end_datetime": base + timedelta(minutes=90),
                }
            )

        # Cancelling frees the slot and removes synced calendar event
        event_id = b1.calendar_event_id.id
        b1.action_cancel()
        self.assertEqual(b1.state, "cancelled")
        self.assertFalse(self.env["calendar.event"].browse(event_id).exists())

        b2 = self.env["complete.room.booking"].create(
            {
                "title": "Rebooked Slot",
                "room_id": self.room.id,
                "start_datetime": base,
                "end_datetime": base + timedelta(minutes=45),
            }
        )
        self.assertEqual(b2.state, "booked")

    def test_quick_book_check_in_and_early_release(self):
        self.assertFalse(self.room.is_occupied_now)
        booking = self.room.action_quick_book(title="Quick Sync", duration_minutes=30)
        self.room.invalidate_recordset(["is_occupied_now"])
        self.assertTrue(self.room.is_occupied_now)
        booking.action_check_in()
        self.assertEqual(booking.state, "checked_in")
        booking.action_release_early()
        self.assertEqual(booking.state, "completed")
        self.room.invalidate_recordset(["is_occupied_now"])
        self.assertFalse(self.room.is_occupied_now)
