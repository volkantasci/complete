# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import json
from datetime import datetime, timedelta

from odoo import Command, fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import HttpCase, TransactionCase, tagged
from odoo.tools import mute_logger
from psycopg2 import IntegrityError


@tagged("post_install", "-at_install")
class TestMeetingRooms(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.office = cls.env["room.office"].create(
            {
                "name": "Downtown HQ",
                "room_properties_definition": [
                    {"name": "capacity", "type": "integer", "string": "Capacity"},
                    {"name": "has_4k", "type": "boolean", "string": "4K Display"},
                ],
            }
        )
        cls.cedar = cls.env["room.room"].create(
            {
                "name": "Cedar Boardroom",
                "office_id": cls.office.id,
                "short_code": "cedar-hq-test",
                "room_properties": {"capacity": 12, "has_4k": True},
            }
        )
        cls.harbor = cls.env["room.room"].create(
            {
                "name": "Harbor Studio",
                "office_id": cls.office.id,
                "short_code": "harbor-st-test",
            }
        )

    def test_a20_office_properties_and_unique_short_code(self):
        self.assertEqual(self.office.display_name, f"Downtown HQ - {self.env.company.name}")
        self.assertEqual(self.cedar.display_name, "Downtown HQ - Cedar Boardroom")
        with self.assertRaises(IntegrityError), self.cr.savepoint(), mute_logger("odoo.sql_db"):
            self.env["room.room"].create(
                {
                    "name": "Duplicate Slug Room",
                    "office_id": self.office.id,
                    "short_code": "cedar-hq-test",
                }
            )

    def test_a21_booking_overlap_inverted_and_back_to_back(self):
        base = datetime(2027, 1, 15, 10, 0, 0)
        self.env["room.booking"].create(
            {
                "name": "Primary Slot",
                "room_id": self.cedar.id,
                "start_datetime": base,
                "stop_datetime": base + timedelta(hours=1),
            }
        )
        for delta_s, delta_e in ((30, 90), (-30, 30), (15, 45)):
            with self.assertRaises(ValidationError):
                self.env["room.booking"].create(
                    {
                        "name": "Overlapping Slot",
                        "room_id": self.cedar.id,
                        "start_datetime": base + timedelta(minutes=delta_s),
                        "stop_datetime": base + timedelta(minutes=delta_e),
                    }
                )
        for delta_s, delta_e in ((120, 60), (120, 120)):
            with self.assertRaises(ValidationError):
                self.env["room.booking"].create(
                    {
                        "name": "Inverted Slot",
                        "room_id": self.cedar.id,
                        "start_datetime": base + timedelta(minutes=delta_s),
                        "stop_datetime": base + timedelta(minutes=delta_e),
                    }
                )
        adjacent = self.env["room.booking"].create(
            {
                "name": "Back-to-Back Slot",
                "room_id": self.cedar.id,
                "start_datetime": base + timedelta(hours=1),
                "stop_datetime": base + timedelta(hours=2),
            }
        )
        parallel_room = self.env["room.booking"].create(
            {
                "name": "Other Room Same Time",
                "room_id": self.harbor.id,
                "start_datetime": base + timedelta(minutes=30),
                "stop_datetime": base + timedelta(minutes=90),
            }
        )
        self.assertTrue(adjacent.id and parallel_room.id)

    def test_a22_live_availability_and_next_booking_start(self):
        now = fields.Datetime.now().replace(microsecond=0)
        active = self.env["room.booking"].create(
            {
                "name": "Now Running",
                "room_id": self.cedar.id,
                "start_datetime": now - timedelta(minutes=15),
                "stop_datetime": now + timedelta(minutes=30),
            }
        )
        later_start = now + timedelta(hours=2)
        self.env["room.booking"].create(
            {
                "name": "Later Sync",
                "room_id": self.cedar.id,
                "start_datetime": later_start,
                "stop_datetime": now + timedelta(hours=3),
            }
        )
        self.cedar.invalidate_recordset(["is_available", "next_booking_start"])
        self.assertFalse(self.cedar.is_available)
        self.assertEqual(self.cedar.next_booking_start, later_start)

        active.write({"stop_datetime": now - timedelta(seconds=5)})
        self.cedar.invalidate_recordset(["is_available", "next_booking_start"])
        self.assertTrue(self.cedar.is_available)

    def test_a23_roles_multicompany_and_empty_list_help(self):
        other_company = self.env["res.company"].create({"name": "North Branch Co"})
        other_office = self.env["room.office"].create(
            {"name": "North Annex", "company_id": other_company.id}
        )
        other_room = self.env["room.room"].create(
            {"name": "North Pod", "office_id": other_office.id, "short_code": "north-pod-test"}
        )
        regular_user = self.env["res.users"].create(
            {
                "name": "Regular Staff",
                "login": "room_regular_staff",
                "group_ids": [Command.set([self.env.ref("base.group_user").id])],
            }
        )
        manager_user = self.env["res.users"].create(
            {
                "name": "Room Admin",
                "login": "room_space_manager",
                "group_ids": [Command.set([self.env.ref("room.group_room_manager").id])],
            }
        )
        self.assertIn(self.cedar, self.env["room.room"].with_user(regular_user).search([]))
        self.assertNotIn(other_room, self.env["room.room"].with_user(regular_user).search([]))
        with self.assertRaises(AccessError):
            self.env["room.room"].with_user(regular_user).create(
                {"name": "Forbidden Room", "office_id": self.office.id}
            )
        booking = self.env["room.booking"].with_user(regular_user).create(
            {
                "name": "Staff Standup",
                "room_id": self.cedar.id,
                "start_datetime": datetime(2027, 2, 1, 9, 0, 0),
                "stop_datetime": datetime(2027, 2, 1, 9, 30, 0),
            }
        )
        booking.with_user(regular_user).unlink()

        self.env["room.room"].search([]).write({"active": False})
        mgr_help = str(self.env["room.booking"].with_user(manager_user).get_empty_list_help(""))
        usr_help = str(self.env["room.booking"].with_user(regular_user).get_empty_list_help(""))
        self.assertIn("Create a Room", mgr_help)
        self.assertNotIn("Create a Room", usr_help)

    def test_bus_notifications_and_websocket_filter(self):
        before_id = self.env["bus.bus"].sudo()._bus_last_id()
        booking = self.env["room.booking"].create(
            {
                "name": "Bus Sync Test",
                "room_id": self.cedar.id,
                "start_datetime": datetime(2027, 3, 1, 10, 0, 0),
                "stop_datetime": datetime(2027, 3, 1, 11, 0, 0),
            }
        )
        booking.write({"name": "Bus Sync Renamed"})
        booking.write({"room_id": self.harbor.id})
        booking.unlink()
        self.cedar.write({"name": "Cedar Boardroom Updated"})
        self.env.cr.precommit.run()
        msgs = self.env["bus.bus"].sudo().search([("id", ">", before_id)])
        types = [json.loads(m.message)["type"] for m in msgs]
        self.assertIn(f"room#{self.cedar.id}/booking/create", types)
        self.assertIn(f"room#{self.cedar.id}/booking/update", types)
        self.assertIn(f"room#{self.cedar.id}/booking/delete", types)
        self.assertIn(f"room#{self.harbor.id}/booking/create", types)
        self.assertIn(f"room#{self.harbor.id}/booking/delete", types)
        self.assertIn(f"room#{self.cedar.id}/reload", types)


@tagged("post_install", "-at_install")
class TestMeetingRoomsKioskHttp(HttpCase):
    def setUp(self):
        super().setUp()
        self.office = self.env["room.office"].create({"name": "Http Test Office"})
        self.room_a = self.env["room.room"].create(
            {"name": "Alpha Room", "office_id": self.office.id, "short_code": "alpha-http"}
        )
        self.room_b = self.env["room.room"].create(
            {"name": "Beta Room", "office_id": self.office.id, "short_code": "beta-http"}
        )
        self.archived = self.env["room.room"].create(
            {
                "name": "Retired Room",
                "office_id": self.office.id,
                "short_code": "retired-http",
                "active": False,
            }
        )

    def _post_jsonrpc(self, path: str, params: dict) -> dict:
        resp = self.url_open(
            path,
            data=json.dumps({"jsonrpc": "2.0", "method": "call", "id": 1, "params": params}),
            headers={"Content-Type": "application/json"},
        )
        return resp.json()

    def test_a24_public_kiosk_routes_and_token_isolation(self):
        ok_page = self.url_open("/room/alpha-http/book")
        self.assertEqual(ok_page.status_code, 200)
        self.assertIn(self.room_a.access_token, ok_page.text)
        self.assertEqual(self.url_open("/room/unknown-slug/book").status_code, 404)
        self.assertEqual(self.url_open("/room/retired-http/book").status_code, 404)
        self.assertEqual(
            self.url_open(f"/room/{self.room_a.access_token}/background").status_code, 204
        )
        self.assertEqual(self.url_open("/room/invalid-token/background").status_code, 404)

        bad_list = self._post_jsonrpc("/room/bad-token/get_existing_bookings", {})
        self.assertIn("NotFound", str(bad_list.get("error", "")))

        start = (fields.Datetime.now() + timedelta(hours=1)).strftime("%Y-%m-%d %H:%M:00")
        stop = (fields.Datetime.now() + timedelta(hours=2)).strftime("%Y-%m-%d %H:%M:00")
        created_res = self._post_jsonrpc(
            f"/room/{self.room_a.access_token}/booking/create",
            {"name": "   ", "start_datetime": start, "stop_datetime": stop},
        )
        booking_a_id = created_res["result"]
        booking_a = self.env["room.booking"].browse(booking_a_id)
        self.assertEqual(booking_a.name, "Public Booking")
        self.assertFalse(booking_a.organizer_id)

        listed = self._post_jsonrpc(f"/room/{self.room_a.access_token}/get_existing_bookings", {})
        self.assertTrue(any(row["id"] == booking_a_id for row in listed["result"]))

        # Cross-room update & delete rejected with NotFound
        cross_upd = self._post_jsonrpc(
            f"/room/{self.room_b.access_token}/booking/{booking_a_id}/update",
            {"name": "Hijacked"},
        )
        self.assertIn("NotFound", str(cross_upd.get("error", "")))
        cross_del = self._post_jsonrpc(
            f"/room/{self.room_b.access_token}/booking/{booking_a_id}/delete",
            {},
        )
        self.assertIn("NotFound", str(cross_del.get("error", "")))
        booking_a.invalidate_recordset()
        self.assertTrue(booking_a.exists())
        self.assertEqual(booking_a.name, "Public Booking")

        # Non-allowlisted fields ignored
        upd = self._post_jsonrpc(
            f"/room/{self.room_a.access_token}/booking/{booking_a_id}/update",
            {
                "name": "Updated Topic",
                "room_id": self.room_b.id,
                "organizer_id": self.env.ref("base.user_admin").id,
            },
        )
        self.assertTrue(upd["result"])
        booking_a.invalidate_recordset()
        self.assertEqual(booking_a.name, "Updated Topic")
        self.assertEqual(booking_a.room_id, self.room_a)
        self.assertFalse(booking_a.organizer_id)

        # Valid delete
        deleted = self._post_jsonrpc(
            f"/room/{self.room_a.access_token}/booking/{booking_a_id}/delete",
            {},
        )
        self.assertTrue(deleted["result"])
        self.assertFalse(booking_a.exists())
