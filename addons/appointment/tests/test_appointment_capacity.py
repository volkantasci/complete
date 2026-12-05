# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, timedelta

from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestAppointmentCapacityAndSecurity(TransactionCase):
    def test_A3_resource_capacity_shareability_dp_combinations_and_congestion_cap(self):
        """A3: Single match, DP linked pair Table 1+2, shareable Table 4, congestion cap."""
        Resource = self.env["appointment.resource"]
        t1 = Resource.create({"name": "T1", "capacity": 2, "sequence": 1, "shareable": False})
        t2 = Resource.create({"name": "T2", "capacity": 2, "sequence": 2, "shareable": False})
        t1.linked_resource_ids = [(4, t2.id)]
        # Verify symmetric non-transitive link
        self.assertIn(t1, t2.linked_resource_ids)
        t3 = Resource.create({"name": "T3", "capacity": 4, "sequence": 3, "shareable": False})
        t4 = Resource.create({"name": "T4", "capacity": 6, "sequence": 4, "shareable": True})

        app_type = self.env["appointment.type"].create(
            {
                "name": "Dining A3",
                "appointment_duration": 2.0,
                "slot_creation_interval": 0.5,
                "min_schedule_hours": 0.0,
                "max_schedule_days": 7,
                "appointment_tz": "UTC",
                "schedule_based_on": "resources",
                "resource_ids": [(6, 0, [t1.id, t2.id, t3.id, t4.id])],
                "manage_capacity": True,
                "slot_interval_capacity": 8,
            }
        )

        slot_start = datetime(2026, 11, 9, 12, 0, 0)
        slot_stop = slot_start + timedelta(hours=2)

        # 1. Party of 4 -> exact single-resource match T3
        alloc1 = app_type._get_resources_for_capacity(
            app_type.resource_ids, slot_start, slot_stop, 4
        )
        self.assertEqual([r.id for r, _c in alloc1], [t3.id])
        self.env["calendar.event"].create(
            {
                "name": "Party 1",
                "appointment_type_id": app_type.id,
                "appointment_status": "booked",
                "start": slot_start,
                "stop": slot_stop,
                "booking_line_ids": [
                    (0, 0, {"appointment_resource_id": t3.id, "capacity_reserved": 4})
                ],
            }
        )

        # 2. T3 occupied -> second party of 4 gets DP linked pair T1 + T2 (2 + 2 = 4)
        alloc2 = app_type._get_resources_for_capacity(
            app_type.resource_ids, slot_start, slot_stop, 4
        )
        self.assertEqual(set(r.id for r, _c in alloc2), {t1.id, t2.id})
        self.assertEqual(sum(c for _r, c in alloc2), 4)
        self.env["calendar.event"].create(
            {
                "name": "Party 2",
                "appointment_type_id": app_type.id,
                "appointment_status": "booked",
                "start": slot_start,
                "stop": slot_stop,
                "booking_line_ids": [
                    (0, 0, {"appointment_resource_id": r.id, "capacity_reserved": c})
                    for r, c in alloc2
                ],
            }
        )

        # 3. Congestion cap slot_interval_capacity = 8 reached (4 + 4 = 8) -> no more slots at 12:00
        self.assertFalse(
            app_type._check_appointment_is_valid_slot(
                slot_start, 2.0, asked_capacity=1, reference_date=datetime(2026, 11, 9, 8, 0, 0)
            )
        )

        # 4. Shareable Table 4: book 2 seats at 14:00 -> 4 seats remain available on T4
        s2_start = datetime(2026, 11, 9, 14, 0, 0)
        s2_stop = s2_start + timedelta(hours=2)
        self.env["calendar.event"].create(
            {
                "name": "Shared 2",
                "appointment_type_id": app_type.id,
                "appointment_status": "booked",
                "start": s2_start,
                "stop": s2_stop,
                "booking_line_ids": [
                    (0, 0, {"appointment_resource_id": t4.id, "capacity_reserved": 2})
                ],
            }
        )
        rem = app_type._get_resources_remaining_capacity(t4, s2_start, s2_stop)
        self.assertEqual(rem[t4.id], 4)

    def test_A6_closing_days_cascade_and_security_roles(self):
        """A6: Scoped Closing Days, cascade delete on resource unlink, User vs Manager ACLs."""
        Resource = self.env["appointment.resource"]
        c1 = Resource.create({"name": "Court A", "capacity": 1, "sequence": 1})
        c2 = Resource.create({"name": "Court B", "capacity": 1, "sequence": 2})
        c3 = Resource.create({"name": "Court C", "capacity": 1, "sequence": 3})

        tennis = self.env["appointment.type"].create(
            {
                "name": "Tennis A6",
                "appointment_duration": 1.0,
                "slot_creation_interval": 1.0,
                "min_schedule_hours": 0.0,
                "max_schedule_days": 7,
                "appointment_tz": "UTC",
                "schedule_based_on": "resources",
                "resource_ids": [(6, 0, [c1.id, c2.id, c3.id])],
            }
        )

        slot_start = datetime(2026, 11, 10, 10, 0, 0)
        slot_stop = slot_start + timedelta(hours=1)
        leave = self.env["appointment.leave"].create(
            {
                "leave_type": "resources",
                "leave_reason": "Resurfacing",
                "date_from": datetime(2026, 11, 10, 0, 0, 0),
                "date_to": datetime(2026, 11, 10, 23, 59, 59),
                "appointment_type_ids": [(6, 0, [tennis.id])],
                "resource_ids": [(6, 0, [c1.id, c2.id])],
            }
        )

        rem = tennis._get_resources_remaining_capacity(tennis.resource_ids, slot_start, slot_stop)
        self.assertEqual(rem[c1.id], 0)
        self.assertEqual(rem[c2.id], 0)
        self.assertEqual(rem[c3.id], 1)

        # Deleting both referenced resources auto-deletes the Closing Day (R10)
        (c1 | c2).unlink()
        self.assertFalse(
            leave.exists(),
            "Closing day must cascade-delete when all referenced resources are deleted",
        )

        # Security roles check: Appointment User can edit own/responsible, cannot edit other's type
        user_1 = self.env["res.users"].create(
            {
                "name": "Appt User 1",
                "login": "appt_user_1_a6",
                "group_ids": [(6, 0, [self.env.ref("appointment.group_appointment_user").id])],
            }
        )
        user_2 = self.env["res.users"].create(
            {
                "name": "Appt User 2",
                "login": "appt_user_2_a6",
                "group_ids": [(6, 0, [self.env.ref("appointment.group_appointment_user").id])],
            }
        )
        own_type = (
            self.env["appointment.type"]
            .with_user(user_1)
            .create(
                {
                    "name": "User 1 Type",
                    "staff_user_ids": [(6, 0, [user_1.id])],
                }
            )
        )
        own_type.with_user(user_1).write({"name": "User 1 Type Updated"})
        self.assertEqual(own_type.name, "User 1 Type Updated")

        with self.assertRaises(AccessError):
            own_type.with_user(user_2).write({"name": "Hijacked"})

        # Admin-only Configuration menus check
        menus = [
            self.env.ref("appointment.menu_appointment_config_reminders"),
            self.env.ref("appointment.menu_appointment_config_resources"),
            self.env.ref("appointment.menu_appointment_config_leaves"),
        ]
        mgr_group = self.env.ref("appointment.group_appointment_manager")
        for menu in menus:
            self.assertIn(mgr_group, menu.group_ids)
            self.assertFalse(user_1.has_group("appointment.group_appointment_manager"))
