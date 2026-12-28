# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged

UTC = ZoneInfo("UTC")


@tagged("post_install", "-at_install")
class TestPlanningDurationDelta(TransactionCase):
    """A1, A2, A4: duration-based calendar days, leaves, auto plan spreading."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.calendar = cls.env["resource.calendar"].create(
            {
                "name": "Duration Mixed",
                "company_id": cls.company.id,
                "attendance_ids": [
                    (0, 0, {"dayofweek": "0", "duration_hours": 8.0}),
                    (0, 0, {"dayofweek": "2", "hour_from": 8.0, "hour_to": 12.0}),
                    (0, 0, {"dayofweek": "2", "hour_from": 13.0, "hour_to": 17.0}),
                ],
            }
        )
        cls.emp = cls.env["hr.employee"].create(
            {
                "name": "Duration Worker",
                "resource_calendar_id": cls.calendar.id,
                "company_id": cls.company.id,
            }
        )
        cls.res = cls.emp.resource_id
        cls.role = cls.env["planning.role"].create({"name": "Tech"})

    def _monday(self):
        today = date.today()
        return today + timedelta(days=(7 - today.weekday()) % 7 + 7)

    def _slot(self, start, end, **extra):
        vals = {
            "resource_ids": [(6, 0, [self.res.id])],
            "role_id": self.role.id,
            "start_datetime": start,
            "end_datetime": end,
        }
        vals.update(extra)
        return self.env["planning.slot"].create(vals)

    def _loc(self, day, hh, mm=0, second=0):
        tz = ZoneInfo(self.res.tz or self.env.user.tz or "UTC")
        return (
            datetime.combine(day, time(hh, mm, second), tzinfo=tz)
            .astimezone(UTC)
            .replace(tzinfo=None)
        )

    def test_a1_duration_based_work_hours_and_whole_day_interval(self):
        mon = self._monday()
        wed = mon + timedelta(days=2)
        start = datetime.combine(mon, time(20, 0))
        end = datetime.combine(wed, time(12, 0))
        slot = self._slot(start, end)
        # 8 (Monday whole day, capped at 8) + 4 (Wednesday morning)
        self.assertAlmostEqual(slot._get_working_hours_for_slot(), 12.0, places=2)
        # Monday work interval spans the whole day (00:00 to 23:59:59.999999)
        tz = ZoneInfo(self.res.tz or self.env.user.tz or "UTC")
        day_start = datetime.combine(mon, time(0, 0), tzinfo=tz).astimezone(UTC)
        day_end = datetime.combine(mon + timedelta(days=1), time(0, 0), tzinfo=tz).astimezone(UTC)
        work_ivs, _cal = self.res._get_planning_valid_work_intervals(day_start, day_end)
        monday_ivs = [(b, e) for b, e, _m in work_ivs[self.res.id]]
        self.assertTrue(monday_ivs)
        local_start = monday_ivs[0][0].astimezone(tz)
        local_stop = monday_ivs[0][1].astimezone(tz)
        self.assertEqual((local_start.hour, local_start.minute), (0, 0))
        self.assertEqual((local_stop.hour, local_stop.minute), (23, 59))

        # 10h shift on Monday counts 8; 3h shift counts 3
        ten_h = self._slot(
            datetime.combine(mon, time(8, 0)), datetime.combine(mon, time(18, 0))
        )
        self.assertAlmostEqual(ten_h._get_working_hours_for_slot(), 8.0, places=2)
        three_h = self._slot(
            datetime.combine(mon, time(9, 0)), datetime.combine(mon, time(12, 0))
        )
        self.assertAlmostEqual(three_h._get_working_hours_for_slot(), 3.0, places=2)

    def test_a2_full_day_and_partial_leave_on_duration_based_day(self):
        mon = self._monday()
        wed = mon + timedelta(days=2)
        slot = self._slot(
            datetime.combine(mon, time(8, 0)), datetime.combine(wed, time(12, 0))
        )
        # Full-day leave on Monday removes the whole day.
        full_leave = self.env["resource.calendar.leaves"].create(
            {
                "name": "Full day",
                "resource_id": self.res.id,
                "calendar_id": self.calendar.id,
                "date_from": self._loc(mon, 0, 0),
                "date_to": self._loc(mon, 23, 59, 59),
            }
        )
        slot.invalidate_recordset()
        self.assertAlmostEqual(slot._get_working_hours_for_slot(), 4.0, places=2)
        full_leave.unlink()

        # Partial leave (12:00-14:00) removes only the covered hours.
        partial_leave = self.env["resource.calendar.leaves"].create(
            {
                "name": "Partial",
                "resource_id": self.res.id,
                "calendar_id": self.calendar.id,
                "date_from": self._loc(mon, 12, 0),
                "date_to": self._loc(mon, 14, 0),
            }
        )
        slot_day = self._slot(
            datetime.combine(mon, time(8, 0)), datetime.combine(mon, time(16, 0))
        )
        slot_day.invalidate_recordset()
        self.assertAlmostEqual(slot_day._get_working_hours_for_slot(), 6.0, places=2)
        partial_leave.unlink()

    def test_a4_auto_plan_duration_day_shares_and_overload(self):
        mon = self._monday()
        # Resource with Monday and Tuesday duration-based 8h days.
        cal2 = self.env["resource.calendar"].create(
            {
                "name": "Mon Tue Duration",
                "company_id": self.company.id,
                "attendance_ids": [
                    (0, 0, {"dayofweek": "0", "duration_hours": 8.0}),
                    (0, 0, {"dayofweek": "1", "duration_hours": 8.0}),
                ],
            }
        )
        emp2 = self.env["hr.employee"].create(
            {
                "name": "Weekday Worker",
                "resource_calendar_id": cal2.id,
                "company_id": self.company.id,
            }
        )
        res2 = emp2.resource_id
        start = datetime.combine(mon, time(8, 0))
        end_full = datetime.combine(mon + timedelta(days=1), time(16, 0))
        # 16 allocated hours over Monday and Tuesday spread proportionally.
        shares = self.env["planning.slot"]._get_duration_based_day_shares(
            res2, start, end_full, 16.0
        )
        self.assertAlmostEqual(shares[res2.id][mon], 8.0, places=2)
        self.assertAlmostEqual(shares[res2.id][mon + timedelta(days=1)], 8.0, places=2)

        # A resource already holding 7h on Monday is rejected for a 16h Mon-Tue shift
        # that would put more than 1h on Monday.
        self.env["planning.slot"].create(
            {
                "resource_ids": [(6, 0, [res2.id])],
                "role_id": self.role.id,
                "start_datetime": start,
                "end_datetime": start + timedelta(hours=7),
                "state": "2_published",
            }
        )
        self.assertFalse(
            self.env["planning.slot"]._filter_available_resource_ids(
                res2, start, end_full, 100.0, allocated_hours=16.0
            )
        )
        # No day offering hours (full leave on both days) rejects the candidate.
        tz = ZoneInfo(res2.tz or self.env.user.tz or "UTC")
        leave = self.env["resource.calendar.leaves"].create(
            {
                "name": "All off",
                "resource_id": res2.id,
                "calendar_id": cal2.id,
                "date_from": (
                    datetime.combine(mon, time(0, 0), tzinfo=tz)
                    .astimezone(UTC)
                    .replace(tzinfo=None)
                ),
                "date_to": (
                    datetime.combine(mon + timedelta(days=1), time(23, 59, 59), tzinfo=tz)
                    .astimezone(UTC)
                    .replace(tzinfo=None)
                ),
            }
        )
        self.assertTrue(
            self.env["planning.slot"]._is_duration_based_overloaded(
                res2, start, end_full, 16.0
            )
        )
        leave.unlink()


@tagged("post_install", "-at_install")
class TestPlanningPrintAndAccessDelta(TransactionCase):
    """A5-A12: print titles, no HR rights, self-service, send, calendar filters."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.role = cls.env["planning.role"].create({"name": "Installer"})
        cls.manager = cls.env["res.users"].create(
            {
                "name": "No HR Manager",
                "login": "no_hr_manager_045",
                "email": "no.hr.manager@example.com",
                "group_ids": [
                    (
                        6,
                        0,
                        [
                            cls.env.ref("base.group_user").id,
                            cls.env.ref("planning.group_planning_manager").id,
                        ],
                    )
                ],
            }
        )
        cls.emp = cls.env["hr.employee"].create(
            {
                "name": "George Harris",
                "work_email": "george.harris@example.com",
                "job_title": "Technician",
                "planning_role_ids": [(6, 0, [cls.role.id])],
                "default_planning_role_id": cls.role.id,
            }
        )
        cls.emp_no_mail = cls.env["hr.employee"].create(
            {"name": "No Mail Worker", "planning_role_ids": [(6, 0, [cls.role.id])]}
        )

    def _next_monday(self):
        today = date.today()
        return today + timedelta(days=(7 - today.weekday()) % 7 + 7)

    def _local(self, day, hh, mm=0):
        tz = ZoneInfo(self.env.user.tz or "UTC")
        return (
            datetime.combine(day, time(hh, mm), tzinfo=tz)
            .astimezone(UTC)
            .replace(tzinfo=None)
        )

    def test_a5_print_title_and_per_day_split(self):
        mon = self._next_monday()
        tz = ZoneInfo(self.env.user.tz or "UTC")
        slot = self.env["planning.slot"].create(
            {
                "resource_ids": [(6, 0, [self.emp.resource_id.id])],
                "role_id": self.role.id,
                "start_datetime": self._local(mon, 9, 0),
                "end_datetime": self._local(mon, 18, 0),
                "allocated_percentage": 75.0,
            }
        )
        # 6h over the 9h span stays partial under both the baseline and the
        # field-service in-schedule-break allocation percentage (R14).
        slot.write({"allocated_hours": 6.0})
        title = self.env["planning.slot"]._print_planning_get_slot_title(
            slot, ["resource_ids"]
        )
        self.assertIn("09:00 AM", title)
        self.assertIn("06:00 PM", title)
        self.assertIn("(6h)", title)
        self.assertIn("George Harris", title)
        role_title = self.env["planning.slot"]._print_planning_get_slot_title(
            slot, ["role_id"]
        )
        self.assertIn("Installer", role_title)
        flat_title = self.env["planning.slot"]._print_planning_get_slot_title(slot, [])
        self.assertIn("George Harris - Installer", flat_title)
        # 1.5h partial shift shows non-breaking space (1h 30m)
        slot.write({"allocated_hours": 1.5})
        t2 = self.env["planning.slot"]._print_planning_get_slot_title(
            slot, ["resource_ids"]
        )
        self.assertIn("(1h\u00a030m)", t2)
        # 100% shows no duration
        slot.write({"allocated_percentage": 100.0, "allocated_hours": 9.0})
        t3 = self.env["planning.slot"]._print_planning_get_slot_title(
            slot, ["resource_ids"]
        )
        self.assertNotIn("(", t3)

        # Multi-day shift Monday 20:00 -> Wednesday 12:00 splits per day against the
        # duration-based whole day (Monday 20:00-23:59, Tuesday full day, Wed 08:00-12:00).
        cal = self.env["resource.calendar"].create(
            {
                "name": "Print Mixed",
                "company_id": self.company.id,
                "attendance_ids": [
                    (0, 0, {"dayofweek": "0", "duration_hours": 8.0}),
                    (0, 0, {"dayofweek": "1", "duration_hours": 8.0}),
                    (0, 0, {"dayofweek": "2", "hour_from": 8.0, "hour_to": 12.0}),
                ],
            }
        )
        emp = self.env["hr.employee"].create(
            {"name": "Print Worker", "resource_calendar_id": cal.id}
        )
        s2 = self.env["planning.slot"].create(
            {
                "resource_ids": [(6, 0, [emp.resource_id.id])],
                "role_id": self.role.id,
                "start_datetime": datetime.combine(mon, time(20, 0)),
                "end_datetime": datetime.combine(mon + timedelta(days=2), time(12, 0)),
            }
        )
        ls = s2.start_datetime.replace(tzinfo=UTC).astimezone(tz)
        le = s2.end_datetime.replace(tzinfo=UTC).astimezone(tz)
        split = s2._print_planning_split_per_day(
            ls, le, mon, mon + timedelta(days=6), tz
        )
        self.assertIn(mon, split)
        self.assertEqual(split[mon][0].strftime("%H:%M"), "20:00")
        self.assertEqual(split[mon][1].strftime("%H:%M"), "23:59")
        tue = mon + timedelta(days=1)
        self.assertEqual(split[tue][0].strftime("%H:%M"), "00:00")
        self.assertEqual(split[tue][1].strftime("%H:%M"), "23:59")
        wed = mon + timedelta(days=2)
        self.assertEqual(split[wed][0].strftime("%H:%M"), "08:00")
        self.assertEqual(split[wed][1].strftime("%H:%M"), "12:00")

    def test_a6_manager_without_hr_rights_resource_rows_and_public_action(self):
        slot = self.env["planning.slot"].create(
            {
                "resource_ids": [(6, 0, [self.emp.resource_id.id])],
                "role_id": self.role.id,
                "start_datetime": datetime.combine(self._next_monday(), time(8, 0)),
                "end_datetime": datetime.combine(self._next_monday(), time(12, 0)),
            }
        )
        res = self.emp.resource_id.with_user(self.manager)
        # Role fields readable/writable without the HR user group.
        self.assertEqual(res.default_role_id, self.role)
        res.write({"default_role_id": self.role.id})
        # Public employee Planning button uses elevated access.
        pub = self.env["hr.employee.public"].with_user(self.manager).browse(self.emp.id)
        action = pub.action_view_planning()
        self.assertEqual(action["res_model"], "planning.slot")
        self.assertIn(
            ("resource_ids", "in", self.emp.resource_id.ids), action["domain"]
        )
        self.assertTrue(slot.exists())
        self.assertTrue(pub.has_slots)
        # Work location lookup without HR rights uses elevated employee access.
        self.assertTrue(self.emp.resource_id._get_work_location())

    def test_a7_self_assign_archived_and_already_assigned(self):
        mon = self._next_monday()
        emp_user = self.env["res.users"].create(
            {
                "name": "Claim Worker",
                "login": "claim_worker_045",
                "group_ids": [
                    (
                        6,
                        0,
                        [
                            self.env.ref("base.group_user").id,
                            self.env.ref("planning.group_planning_user").id,
                        ],
                    )
                ],
            }
        )
        claim_emp = self.env["hr.employee"].create(
            {
                "name": "Claim Worker",
                "user_id": emp_user.id,
                "work_email": "claim@example.com",
            }
        )
        start = datetime.combine(mon, time(8, 0))
        end = start + timedelta(hours=4)
        open_slot = self.env["planning.slot"].create(
            {
                "role_id": self.role.id,
                "start_datetime": start,
                "end_datetime": end,
                "state": "2_published",
            }
        )
        open_slot.with_user(emp_user).action_self_assign()
        self.assertIn(claim_emp.resource_id, open_slot.resource_ids)
        # Claiming again fails with the already-assigned message.
        with self.assertRaises(UserError) as ctx:
            open_slot.with_user(emp_user).action_self_assign()
        self.assertIn("already assigned", str(ctx.exception))
        # Archived employee record fails with the restore message.
        claim_emp.action_archive()
        open2 = self.env["planning.slot"].create(
            {
                "role_id": self.role.id,
                "start_datetime": start + timedelta(days=1),
                "end_datetime": start + timedelta(days=1, hours=4),
                "state": "2_published",
            }
        )
        with self.assertRaises(UserError) as ctx2:
            open2.with_user(emp_user).action_self_assign()
        self.assertIn("restore", str(ctx2.exception))
        claim_emp.action_unarchive()

    def test_a8_self_unassign_guard_switch_clearing_and_replacement_email(self):
        mon = self._next_monday()
        self.company.planning_employee_unavailabilities = "switch"
        emp_user = self.env["res.users"].create(
            {
                "name": "Shift Worker",
                "login": "shift_worker_045",
                "group_ids": [
                    (
                        6,
                        0,
                        [
                            self.env.ref("base.group_user").id,
                            self.env.ref("planning.group_planning_user").id,
                        ],
                    )
                ],
            }
        )
        worker = self.env["hr.employee"].create(
            {
                "name": "Shift Worker",
                "user_id": emp_user.id,
                "work_email": "shift@example.com",
            }
        )
        start = datetime.combine(mon, time(8, 0))
        end = start + timedelta(hours=4)
        slot = self.env["planning.slot"].create(
            {
                "resource_ids": [(6, 0, [worker.resource_id.id])],
                "role_id": self.role.id,
                "start_datetime": start,
                "end_datetime": end,
                "state": "2_published",
            }
        )
        # Request a replacement, then dates change clears it even for a user without HR
        slot.with_user(emp_user).action_switch_shift()
        self.assertTrue(slot.switch_employee_ids)
        slot.with_user(emp_user).sudo().write(
            {"end_datetime": end + timedelta(hours=1)}
        )
        self.assertFalse(slot.switch_employee_ids)
        # Non-manager removing themselves in a company not allowing self-unassign -> error
        self.company.planning_employee_unavailabilities = "switch"
        with self.assertRaises(UserError):
            slot.with_user(emp_user).write({"resource_ids": [(6, 0, [])]})
        # Manager is exempt
        slot.with_user(self.manager).write({"resource_ids": [(6, 0, [])]})
        self.assertFalse(slot.resource_ids)

    def test_a9_a10_single_send_missing_work_email(self):
        mon = self._next_monday()
        start = datetime.combine(mon, time(8, 0))
        end = start + timedelta(hours=4)
        slot = self.env["planning.slot"].create(
            {
                "resource_ids": [(6, 0, [self.emp_no_mail.resource_id.id])],
                "role_id": self.role.id,
                "start_datetime": start,
                "end_datetime": end,
            }
        )
        res = slot.with_user(self.manager).action_send()
        self.assertEqual(res["params"]["type"], "warning")
        self.assertEqual(slot.state, "2_published")
        # Resending a published shift with no email still warns
        res2 = slot.with_user(self.manager).action_send()
        self.assertEqual(res2["params"]["type"], "warning")
        # A shift with one email and one without publishes and sends to the reachable one
        both_res = [self.emp.resource_id.id, self.emp_no_mail.resource_id.id]
        slot2 = self.env["planning.slot"].create(
            {
                "resource_ids": [(6, 0, both_res)],
                "role_id": self.role.id,
                "start_datetime": start + timedelta(days=1),
                "end_datetime": start + timedelta(days=1, hours=4),
            }
        )
        res3 = slot2.with_user(self.manager).action_send()
        self.assertEqual(res3["params"]["type"], "success")
        self.assertEqual(slot2.state, "2_published")
        # Unpublish resets only published shifts with public employees
        unpub = slot2.with_user(self.manager).action_unpublish()
        self.assertEqual(unpub["params"]["type"], "success")
        self.assertEqual(slot2.state, "1_draft")

    def test_a11_publish_wizard_skips_shift_without_reachable_recipient(self):
        mon = self._next_monday()
        start = datetime.combine(mon, time(8, 0))
        end = start + timedelta(hours=4)
        unreachable = self.env["planning.slot"].create(
            {
                "resource_ids": [(6, 0, [self.emp_no_mail.resource_id.id])],
                "role_id": self.role.id,
                "start_datetime": start,
                "end_datetime": end,
            }
        )
        reachable = self.env["planning.slot"].create(
            {
                "resource_ids": [(6, 0, [self.emp.resource_id.id])],
                "role_id": self.role.id,
                "start_datetime": start,
                "end_datetime": end,
            }
        )
        wiz = self.env["planning.send"].with_user(self.manager).create(
            {
                "start_datetime": start - timedelta(hours=1),
                "end_datetime": end + timedelta(hours=1),
                "include_unassigned": True,
            }
        )
        # Non-HR manager sees the employee field read-only
        self.assertFalse(wiz.with_user(self.manager).can_edit_employees)
        res = wiz.with_user(self.manager).action_send()
        self.assertEqual(res["type"], "ir.actions.client")
        self.assertEqual(unreachable.state, "1_draft")
        self.assertEqual(reachable.state, "2_published")
        self.assertEqual(res["params"]["type"], "info")
        # Sending again sends nothing new (already published)
        res2 = wiz.with_user(self.manager).action_send()
        self.assertEqual(res2["params"]["type"], "danger")

    def test_a12_calendar_filters_created_once_and_preserved(self):
        res_filter = self.env["planning.calendar.resource"]
        rows = res_filter.get_calendar_filters(self.manager.id)
        self.assertTrue(any(not r["resource_id"] for r in rows))
        # Give the manager an active resource: its filter is created once, idempotently.
        own_res = self.env["resource.resource"].create(
            {
                "name": "Manager Resource",
                "user_id": self.manager.id,
                "resource_type": "user",
            }
        )
        rows2 = res_filter.get_calendar_filters(self.manager.id)
        owned = [
            r
            for r in rows2
            if r["resource_id"] and r["resource_id"][0] == own_res.id
        ]
        self.assertEqual(len(owned), 1)
        # Unchecking an existing filter and calling again preserves its checked state
        open_row = self.env["planning.calendar.resource"].browse(
            [r["id"] for r in rows2 if not r["resource_id"]][0]
        )
        open_row.write({"checked": False})
        rows3 = res_filter.get_calendar_filters(self.manager.id)
        open_after = [r for r in rows3 if not r["resource_id"]]
        self.assertEqual(len(open_after), 1)
        self.assertFalse(open_after[0]["checked"])
        owned_after = [
            r
            for r in rows3
            if r["resource_id"] and r["resource_id"][0] == own_res.id
        ]
        self.assertEqual(len(owned_after), 1)
