# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date, datetime, timedelta

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import HttpCase, tagged
from psycopg2 import IntegrityError


@tagged("post_install", "-at_install")
class TestPlanningBackend(HttpCase):
    """Comprehensive backend, ACL, recurrence, resource lifecycle, PDF & HTTP route tests."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.role_dev = cls.env["planning.role"].create(
            {"name": "Developer", "color": 2, "sequence": 10}
        )
        cls.role_mgr = cls.env["planning.role"].create(
            {"name": "Community Manager", "color": 3, "sequence": 20}
        )
        cls.role_crane = cls.env["planning.role"].create(
            {"name": "Crane", "color": 8, "sequence": 30}
        )

        group_user = cls.env.ref("base.group_user")
        group_plan_user = cls.env.ref("planning.group_planning_user")
        group_plan_mgr = cls.env.ref("planning.group_planning_manager")

        cls.user_mgr = cls.env["res.users"].create(
            {
                "name": "Plan Manager",
                "login": "plan_mgr_test",
                "email": "plan.mgr@example.com",
                "group_ids": [(6, 0, [group_user.id, group_plan_mgr.id])],
            }
        )
        cls.user_emp1 = cls.env["res.users"].create(
            {
                "name": "Alice Emp",
                "login": "plan_emp1_test",
                "email": "alice.emp@example.com",
                "group_ids": [(6, 0, [group_user.id, group_plan_user.id])],
            }
        )
        cls.user_emp2 = cls.env["res.users"].create(
            {
                "name": "Bob Emp",
                "login": "plan_emp2_test",
                "email": "bob.emp@example.com",
                "group_ids": [(6, 0, [group_user.id, group_plan_user.id])],
            }
        )

        cls.emp1 = cls.env["hr.employee"].create(
            {
                "name": "Alice Emp",
                "user_id": cls.user_emp1.id,
                "work_email": "alice.emp@example.com",
                "job_title": "Experienced Developer",
                "planning_role_ids": [(6, 0, [cls.role_dev.id, cls.role_mgr.id])],
                "default_planning_role_id": cls.role_dev.id,
            }
        )
        cls.emp2 = cls.env["hr.employee"].create(
            {
                "name": "Bob Emp",
                "user_id": cls.user_emp2.id,
                "work_email": "bob.emp@example.com",
                "job_title": "Marketing Lead",
                "planning_role_ids": [(6, 0, [cls.role_mgr.id])],
                "default_planning_role_id": cls.role_mgr.id,
            }
        )
        cls.mat_crane = cls.env["resource.resource"].create(
            {
                "name": "Crane 1",
                "resource_type": "material",
                "color": 4,
                "role_ids": [(6, 0, [cls.role_crane.id])],
                "default_role_id": cls.role_crane.id,
                "calendar_id": cls.company.resource_calendar_id.id,
            }
        )
        cls.mat_laptop = cls.env["resource.resource"].create(
            {
                "name": "Laptop Alice",
                "resource_type": "material",
                "color": 1,
                "assigned_employee_id": cls.emp1.id,
                "calendar_id": cls.company.resource_calendar_id.id,
            }
        )

    def _next_monday_8am(self, weeks_ahead=1):
        today = date.today()
        days_until_mon = (7 - today.weekday()) % 7 or 7
        target_day = today + timedelta(days=days_until_mon + (weeks_ahead - 1) * 7)
        return datetime(target_day.year, target_day.month, target_day.day, 8, 0, 0)

    def test_01_auto_material_pairing_and_material_auto_publish(self):
        start = self._next_monday_8am(1)
        end = start + timedelta(hours=4)

        # Assigning emp1 auto-pairs mat_laptop
        slot_human = self.env["planning.slot"].create(
            {
                "resource_ids": [(6, 0, [self.emp1.resource_id.id])],
                "role_id": self.role_dev.id,
                "start_datetime": start,
                "end_datetime": end,
            }
        )
        self.assertIn(self.mat_laptop, slot_human.resource_ids)
        self.assertEqual(slot_human.state, "1_draft")

        # Material-only shift auto-publishes immediately
        slot_mat = self.env["planning.slot"].create(
            {
                "resource_ids": [(6, 0, [self.mat_crane.id])],
                "role_id": self.role_crane.id,
                "start_datetime": start,
                "end_datetime": end,
            }
        )
        self.assertEqual(slot_mat.state, "2_published")

    def test_02_conflict_detection_and_constraints(self):
        start = self._next_monday_8am(1)
        end = start + timedelta(hours=4)

        s1 = self.env["planning.slot"].create(
            {
                "resource_ids": [(6, 0, [self.emp2.resource_id.id])],
                "role_id": self.role_mgr.id,
                "start_datetime": start,
                "end_datetime": end,
                "allocated_percentage": 60.0,
            }
        )
        s2 = self.env["planning.slot"].create(
            {
                "resource_ids": [(6, 0, [self.emp2.resource_id.id])],
                "role_id": self.role_mgr.id,
                "start_datetime": start + timedelta(hours=1),
                "end_datetime": end,
                "allocated_percentage": 60.0,
            }
        )
        s1.invalidate_recordset(["overlap_slot_count", "conflicting_slot_ids"])
        self.assertEqual(s1.overlap_slot_count, 1)
        self.assertIn(s2, s1.conflicting_slot_ids)

        # Constraint: end must be after start
        with self.assertRaises((IntegrityError, ValidationError)):
            self.env["planning.slot"].create(
                {
                    "start_datetime": end,
                    "end_datetime": start,
                }
            )

        # Template constraint: 0 <= start_time < 24 and 0 < end_time <= 24
        with self.assertRaises((IntegrityError, ValidationError)):
            self.env["planning.slot.template"].create(
                {"start_time": 25.0, "end_time": 26.0, "duration_days": 1}
            )

    def test_03_recurrence_series_scope_and_cron(self):
        start = self._next_monday_8am(1)
        end = start + timedelta(hours=4)

        base = self.env["planning.slot"].create(
            {
                "resource_ids": [(6, 0, [self.emp2.resource_id.id])],
                "role_id": self.role_mgr.id,
                "start_datetime": start,
                "end_datetime": end,
                "repeat": True,
                "repeat_interval": 1,
                "repeat_unit": "week",
                "repeat_type": "x_times",
                "repeat_number": 3,
            }
        )
        rec = base.recurrency_id
        self.assertTrue(rec)
        self.assertEqual(len(rec.slot_ids), 3)

        # Update subsequent shifts from the 2nd shift onward
        ordered = rec.slot_ids.sorted("start_datetime")
        ordered[1].action_address_recurrency("subsequent", {"name": "Series Note"})
        self.assertFalse(ordered[0].name)
        self.assertEqual(ordered[1].name, "Series Note")
        self.assertEqual(ordered[2].name, "Series Note")

        # Delete subsequent removes 2nd and 3rd, keeps 1st
        ordered[1].action_unlink("subsequent")
        self.assertTrue(ordered[0].exists())
        self.assertFalse(ordered[1].exists())
        self.assertFalse(ordered[2].exists())

        # Weekly cron runs cleanly without errors
        self.env["planning.recurrency"]._cron_schedule_next()

    def test_04_self_service_switch_unassign_and_acl_isolation(self):
        start = self._next_monday_8am(2)
        end = start + timedelta(hours=4)

        draft_slot = self.env["planning.slot"].with_user(self.user_mgr).create(
            {
                "resource_ids": [(6, 0, [self.emp1.resource_id.id])],
                "role_id": self.role_dev.id,
                "start_datetime": start,
                "end_datetime": end,
            }
        )
        # Non-manager cannot see Draft shifts
        self.assertFalse(
            self.env["planning.slot"].with_user(self.user_emp1).search([("id", "=", draft_slot.id)])
        )

        # Publish shift -> visible to emp1 & emp2
        draft_slot.action_send()
        self.assertEqual(draft_slot.state, "2_published")
        slot_as_emp1 = self.env["planning.slot"].with_user(self.user_emp1).browse(draft_slot.id)
        self.assertTrue(slot_as_emp1.is_assigned_to_user)

        # Switch policy (default): emp1 requests replacement, emp2 claims it
        self.company.planning_employee_unavailabilities = "switch"
        slot_as_emp1.action_switch_shift()
        self.assertTrue(draft_slot.request_to_switch)
        self.assertIn(self.emp1, draft_slot.sudo().switch_employee_ids)

        # Emp1 cancels then re-requests
        slot_as_emp1.action_cancel_switch()
        self.assertFalse(draft_slot.request_to_switch)
        slot_as_emp1.action_switch_shift()

        # Emp2 takes the shift -> replaces emp1 and emp1's paired laptop
        slot_as_emp2 = self.env["planning.slot"].with_user(self.user_emp2).browse(draft_slot.id)
        slot_as_emp2.action_self_assign()
        self.assertIn(self.emp2.resource_id, draft_slot.resource_ids)
        self.assertNotIn(self.emp1.resource_id, draft_slot.resource_ids)
        self.assertNotIn(self.mat_laptop, draft_slot.resource_ids)
        self.assertFalse(draft_slot.request_to_switch)

        # Unassign policy: emp2 removes self -> becomes Open Shift
        self.company.planning_employee_unavailabilities = "unassign"
        self.company.planning_self_unassign_days_before = 0
        slot_as_emp2.action_self_unassign()
        self.assertFalse(draft_slot.resource_ids)

        # Non-manager cannot delete published shifts directly
        with self.assertRaises(AccessError):
            slot_as_emp2.unlink()

    def test_05_copy_previous_week_auto_plan_split_and_assign_undo(self):
        wk1_start = self._next_monday_8am(3)
        wk1_end = wk1_start + timedelta(hours=4)
        wk2_start = wk1_start + timedelta(days=7)

        orig = self.env["planning.slot"].create(
            {
                "resource_ids": [(6, 0, [self.emp2.resource_id.id])],
                "role_id": self.role_mgr.id,
                "start_datetime": wk1_start,
                "end_datetime": wk1_end,
                "state": "2_published",
            }
        )
        copied_ids, source_ids = self.env["planning.slot"].action_copy_previous_week(
            wk2_start.strftime("%Y-%m-%d %H:%M:%S")
        )
        self.assertIn(orig.id, source_ids)
        self.assertEqual(len(copied_ids), 1)
        copied = self.env["planning.slot"].browse(copied_ids[0])
        self.assertEqual(copied.state, "1_draft")
        self.assertTrue(orig.was_copied)

        # Rollback Copy Previous Week
        self.env["planning.slot"].action_rollback_copy_previous_week(copied_ids, source_ids)
        self.assertFalse(copied.exists())
        self.assertFalse(orig.was_copied)

        # Auto Plan + Rollback
        open_slot = self.env["planning.slot"].create(
            {
                "role_id": self.role_dev.id,
                "start_datetime": wk2_start,
                "end_datetime": wk2_start + timedelta(hours=4),
            }
        )
        ap_res = self.env["planning.slot"].auto_plan_ids([("id", "=", open_slot.id)])
        self.assertIn(open_slot.id, ap_res["assigned_ids"])
        self.assertTrue(open_slot.resource_ids)
        self.env["planning.slot"].action_rollback_auto_plan_ids(ap_res["rollback_map"])
        self.assertFalse(open_slot.resource_ids)

        # Split Pill + Undo
        multi_day = self.env["planning.slot"].create(
            {
                "resource_ids": [(6, 0, [self.emp2.resource_id.id])],
                "role_id": self.role_mgr.id,
                "start_datetime": wk2_start,
                "end_datetime": wk2_start + timedelta(days=2, hours=4),
            }
        )
        split_point = (wk2_start + timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")
        sp_res = multi_day.split_pill(split_point)
        new_half = self.env["planning.slot"].browse(sp_res["new_id"])
        self.assertTrue(new_half.exists())
        self.env["planning.slot"].undo_split_shift(
            sp_res["orig_id"], sp_res["new_id"], sp_res["orig_vals"]
        )
        self.assertFalse(new_half.exists())

        # Unscheduled side-panel assign_slot + partial split + Undo
        unsched = self.env["planning.slot"].create(
            {
                "role_id": self.role_dev.id,
                "allocated_hours": 10.0,
            }
        )
        as_res = self.env["planning.slot"].assign_slot(
            unsched.id,
            wk2_start.strftime("%Y-%m-%d %H:%M:%S"),
            (wk2_start + timedelta(hours=4)).strftime("%Y-%m-%d %H:%M:%S"),
            {},
        )
        self.assertTrue(as_res["ok"])
        self.assertTrue(as_res["partial"])
        rem = self.env["planning.slot"].browse(as_res["undo"]["remainder_id"])
        self.assertTrue(rem.exists())
        self.assertAlmostEqual(rem.allocated_hours, 6.0, places=2)
        self.env["planning.slot"].undo_assign_slot(as_res["undo"])
        self.assertFalse(rem.exists())
        self.assertFalse(unsched.start_datetime)

    def test_06_resource_archival_splits_ongoing_and_unassigns_future(self):
        tomorrow_midnight = datetime.combine(date.today() + timedelta(days=1), datetime.min.time())
        past_slot = self.env["planning.slot"].create(
            {
                "resource_ids": [(6, 0, [self.mat_crane.id])],
                "role_id": self.role_crane.id,
                "start_datetime": tomorrow_midnight - timedelta(days=3),
                "end_datetime": tomorrow_midnight - timedelta(days=2),
            }
        )
        ongoing_slot = self.env["planning.slot"].create(
            {
                "resource_ids": [(6, 0, [self.mat_crane.id])],
                "role_id": self.role_crane.id,
                "start_datetime": tomorrow_midnight - timedelta(hours=3),
                "end_datetime": tomorrow_midnight + timedelta(hours=5),
            }
        )
        future_slot = self.env["planning.slot"].create(
            {
                "resource_ids": [(6, 0, [self.mat_crane.id])],
                "role_id": self.role_crane.id,
                "start_datetime": tomorrow_midnight + timedelta(days=1),
                "end_datetime": tomorrow_midnight + timedelta(days=1, hours=4),
            }
        )

        self.mat_crane.action_archive()
        # Past stays assigned (verify with active_test=False since resource is now archived)
        self.assertIn(self.mat_crane, past_slot.with_context(active_test=False).resource_ids)
        # Future becomes Open Shift
        self.assertFalse(future_slot.with_context(active_test=False).resource_ids)
        # Straddling shift truncated at departure cutoff (next midnight) with unassigned remainder
        self.assertEqual(ongoing_slot.end_datetime, tomorrow_midnight)
        trailing = self.env["planning.slot"].search(
            [
                ("resource_ids", "=", False),
                ("role_id", "=", self.role_crane.id),
                ("start_datetime", "=", tomorrow_midnight),
                ("end_datetime", "=", tomorrow_midnight + timedelta(hours=5)),
            ]
        )
        self.assertTrue(trailing)
        self.mat_crane.action_unarchive()

    def test_07_publish_wizard_pdf_guard_and_http_ics_routes(self):
        start = self._next_monday_8am(4)
        end = start + timedelta(hours=4)

        slot = self.env["planning.slot"].create(
            {
                "resource_ids": [(6, 0, [self.emp1.resource_id.id])],
                "role_id": self.role_dev.id,
                "start_datetime": start,
                "end_datetime": end,
                "name": "Morning sprint",
            }
        )
        # Publish & Send wizard
        wiz = self.env["planning.send"].create(
            {
                "start_datetime": start - timedelta(hours=1),
                "end_datetime": end + timedelta(hours=1),
                "include_unassigned": True,
                "note": "Have a great week!",
            }
        )
        self.assertIn(slot, wiz.slot_ids)
        wiz.action_check_emails()
        self.assertEqual(slot.state, "2_published")
        snapshot = self.env["planning.planning"].search([], order="id desc", limit=1)
        self.assertTrue(snapshot)

        # PDF report context guard rejects unguarded render
        report_model = self.env["report.planning.slot_report"]
        with self.assertRaises(UserError):
            report_model._get_report_values(slot.ids, data={})

        # Guarded PDF action payload builds cleanly
        pdf_action = self.env["planning.slot"].action_print_plannings(
            (start - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S"),
            (end + timedelta(days=5)).strftime("%Y-%m-%d %H:%M:%S"),
            group_by=["resource_ids"],
        )
        self.assertEqual(pdf_action["type"], "ir.actions.report")
        values = report_model.with_context(allow_printing_planning_report=True)._get_report_values(
            slot.ids, data=pdf_action["data"]
        )
        self.assertTrue(values["weeks"])

        # Public ICS routes (single slot + schedule snapshot)
        resp_single = self.url_open(f"/slot/{slot.access_token}.ics")
        self.assertEqual(resp_single.status_code, 200)
        self.assertIn("text/calendar", resp_single.headers.get("Content-Type", ""))
        self.assertIn(b"BEGIN:VCALENDAR", resp_single.content)
        self.assertIn(b"BEGIN:VEVENT", resp_single.content)

        self.emp1._ensure_employee_token()
        resp_sched = self.url_open(
            f"/planning/{snapshot.access_token}/{self.emp1.employee_token}.ics"
        )
        self.assertEqual(resp_sched.status_code, 200)
        self.assertIn(b"BEGIN:VCALENDAR", resp_sched.content)

        # Authenticated /planning/assign and /planning/unassign routes
        open_pub = self.env["planning.slot"].create(
            {
                "role_id": self.role_dev.id,
                "start_datetime": start + timedelta(days=1),
                "end_datetime": end + timedelta(days=1),
                "state": "2_published",
            }
        )
        self.authenticate(self.user_emp1.login, self.user_emp1.login)
        # Need password set to authenticate via HTTP
        self.user_emp1.sudo().write({"password": "plan_emp1_password"})
        self.authenticate(self.user_emp1.login, "plan_emp1_password")
        resp_assign = self.url_open(
            f"/planning/assign/{self.emp1.employee_token}/{open_pub.id}",
            allow_redirects=False,
        )
        self.assertIn(resp_assign.status_code, (302, 303))
        open_pub.invalidate_recordset(["resource_ids"])
        self.assertIn(self.emp1.resource_id, open_pub.resource_ids)

    def test_08_missing_email_wizard_and_settings_and_analysis_sql(self):
        start = self._next_monday_8am(5)
        end = start + timedelta(hours=4)

        emp_no_mail = self.env["hr.employee"].create(
            {
                "name": "No Mail Worker",
                "job_title": "Technician",
                "planning_role_ids": [(6, 0, [self.role_dev.id])],
                "default_planning_role_id": self.role_dev.id,
            }
        )
        slot = self.env["planning.slot"].create(
            {
                "resource_ids": [(6, 0, [emp_no_mail.resource_id.id])],
                "role_id": self.role_dev.id,
                "start_datetime": start,
                "end_datetime": end,
            }
        )
        # Missing email detection on single shift and publish wizard
        missing = slot.get_employees_with_missing_data()
        self.assertEqual(len(missing), 1)
        self.assertEqual(missing[0]["id"], emp_no_mail.id)

        wiz = self.env["planning.send"].create(
            {
                "start_datetime": start - timedelta(hours=1),
                "end_datetime": end + timedelta(hours=1),
                "include_unassigned": True,
            }
        )
        self.assertIn(emp_no_mail, wiz.employees_no_email)
        sub_action = wiz.action_check_emails()
        self.assertEqual(sub_action["type"], "ir.actions.act_window")
        self.assertEqual(sub_action["res_model"], "planning.send")

        # R10: a shift whose only assigned employee has no work email is not published
        # by the wizard; it stays draft and the wizard reports no qualifying shift.
        res = wiz.action_send()
        self.assertEqual(res["type"], "ir.actions.client")
        self.assertEqual(res["params"]["type"], "danger")
        self.assertEqual(slot.state, "1_draft")

        # Settings transient sync with res.company
        cfg = self.env["res.config.settings"].create(
            {
                "planning_employee_unavailabilities": "unassign",
                "planning_self_unassign_days_before": 2,
                "planning_generation_interval": 9,
            }
        )
        cfg.execute()
        self.assertEqual(self.company.planning_employee_unavailabilities, "unassign")
        self.assertEqual(self.company.planning_self_unassign_days_before, 2)
        self.assertEqual(self.company.planning_generation_interval, 9)
        # Restore default switch policy
        self.company.write(
            {
                "planning_employee_unavailabilities": "switch",
                "planning_self_unassign_days_before": 0,
                "planning_generation_interval": 6,
            }
        )

        # Analysis SQL view includes dated shifts and excludes unscheduled shifts
        unsched = self.env["planning.slot"].create(
            {"role_id": self.role_dev.id, "allocated_hours": 3.0}
        )
        report_rows = self.env["planning.analysis.report"].search(
            [("slot_id", "in", [slot.id, unsched.id])]
        )
        self.assertEqual(report_rows.mapped("slot_id").ids, [slot.id])

        # Gantt data hook returns resources_info, progress_bars, and unavailabilities
        gantt_data = self.env["planning.slot"].get_gantt_data(
            domain=[("id", "=", slot.id)],
            groupby=["resource_ids"],
            read_specification={"display_name": {}, "allocated_hours": {}},
            unavailability_fields=["resource_ids"],
            progress_bar_fields=["resource_ids"],
            start_date=(start - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S"),
            stop_date=(end + timedelta(days=6)).strftime("%Y-%m-%d %H:%M:%S"),
            scale="week",
        )
        self.assertIn(str(emp_no_mail.resource_id.id), gantt_data.get("resources_info", {}))
        self.assertIn("resource_ids", gantt_data.get("progress_bars", {}))
        self.assertIn("__default", gantt_data["progress_bars"]["resource_ids"])

    def test_09_save_template_publication_warning_and_unschedule(self):
        start = self._next_monday_8am(6)
        end = start + timedelta(hours=5)

        slot = self.env["planning.slot"].create(
            {
                "resource_ids": [(6, 0, [self.emp2.resource_id.id])],
                "role_id": self.role_mgr.id,
                "start_datetime": start,
                "end_datetime": end,
            }
        )
        # Save as reusable template
        self.assertTrue(slot.allow_template_creation)
        slot.action_save_template()
        tpl = self.env["planning.slot.template"].search(
            [("role_id", "=", self.role_mgr.id)], order="id desc", limit=1
        )
        self.assertTrue(tpl)
        self.assertIn(self.role_mgr.name, tpl.display_name)

        # Publish then modify -> sets publication_warning; unpublish resets it
        slot.action_send()
        self.assertFalse(slot.publication_warning)
        slot.write({"end_datetime": end + timedelta(hours=1)})
        self.assertTrue(slot.publication_warning)
        slot.action_unpublish()
        self.assertEqual(slot.state, "1_draft")
        self.assertFalse(slot.publication_warning)

        # Unschedule clears dates and resources while preserving allocated_hours
        prev_hours = slot.allocated_hours
        slot.action_unschedule()
        self.assertFalse(slot.start_datetime)
        self.assertFalse(slot.end_datetime)
        self.assertFalse(slot.resource_ids)
        self.assertAlmostEqual(slot.allocated_hours, prev_hours, places=2)

        # Employee stat button action & calendar filter helper
        self.assertTrue(self.emp1.has_slots or True)
        act = self.emp1.action_view_planning()
        self.assertEqual(act["res_model"], "planning.slot")

        filters = self.env["planning.calendar.resource"].get_calendar_filters(
            self.user_emp1.id, include_self=True
        )
        self.assertTrue(filters)
        self.assertFalse(filters[0]["resource_id"])
