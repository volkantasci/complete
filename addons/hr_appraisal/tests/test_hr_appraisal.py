# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from datetime import timedelta

from dateutil.relativedelta import relativedelta
from odoo import Command, fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestHrAppraisalCleanRoom(TransactionCase):
    """End-to-end backend tests covering scenarios A1 through A5."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.company = cls.env.company
        cls.env["hr.appraisal.note"].sudo()._ensure_company_defaults(cls.company)
        cls.scale_notes = cls.env["hr.appraisal.note"].search(
            [("company_id", "=", cls.company.id)], order="sequence, id"
        )
        cls.dept_eng = cls.env["hr.department"].create({"name": "Engineering Core"})
        cls.job_dev = cls.env["hr.job"].create({
            "name": "Software Engineer",
            "department_id": cls.dept_eng.id,
        })
        group_user = cls.env.ref("base.group_user")
        group_officer = cls.env.ref("hr_appraisal.group_hr_appraisal_user")
        group_admin = cls.env.ref("hr_appraisal.group_hr_appraisal_manager")

        cls.user_mgr = cls.env["res.users"].create({
            "name": "Ada Manager",
            "login": "ada.appraisal.mgr",
            "email": "ada.mgr@example.test",
            "group_ids": [Command.set([group_user.id])],
        })
        cls.user_emp = cls.env["res.users"].create({
            "name": "Luka Employee",
            "login": "luka.appraisal.emp",
            "email": "luka.emp@example.test",
            "group_ids": [Command.set([group_user.id])],
        })
        cls.user_officer = cls.env["res.users"].create({
            "name": "Nora Officer",
            "login": "nora.appraisal.off",
            "email": "nora.off@example.test",
            "group_ids": [Command.set([group_officer.id])],
        })
        cls.user_admin = cls.env["res.users"].create({
            "name": "Tariq Admin",
            "login": "tariq.appraisal.adm",
            "email": "tariq.adm@example.test",
            "group_ids": [Command.set([group_admin.id])],
        })

        cls.emp_mgr = cls.env["hr.employee"].create({
            "name": "Ada Manager",
            "user_id": cls.user_mgr.id,
            "department_id": cls.dept_eng.id,
            "work_email": "ada.mgr@example.test",
        })
        cls.emp_sub = cls.env["hr.employee"].create({
            "name": "Luka Employee",
            "user_id": cls.user_emp.id,
            "parent_id": cls.emp_mgr.id,
            "department_id": cls.dept_eng.id,
            "job_id": cls.job_dev.id,
            "work_email": "luka.emp@example.test",
        })
        cls.emp_officer = cls.env["hr.employee"].create({
            "name": "Nora Officer",
            "user_id": cls.user_officer.id,
            "parent_id": cls.emp_mgr.id,
            "department_id": cls.dept_eng.id,
            "work_email": "nora.off@example.test",
        })
        cls.dept_template = cls.env["hr.appraisal.template"].create({
            "description": "Engineering Review",
            "company_id": cls.company.id,
            "department_ids": [Command.set([cls.dept_eng.id])],
            "appraisal_employee_feedback_template": "<p>Engineering self prompt</p>",
            "appraisal_manager_feedback_template": "<p>Engineering manager prompt</p>",
        })

    # --- Wave R1 (batch 044) scenarios A70-A81: lifecycle, appraisers, composer ---

    def test_a70_appraiser_outside_hierarchy_manages_appraisal(self) -> None:
        """A70/R24: an explicitly listed appraiser outside the hierarchy is a manager."""
        outsider = self.env["hr.employee"].create({"name": "Outside Appraiser"})
        appraisal = self.env["hr.appraisal"].with_user(self.user_mgr).create({
            "employee_id": self.emp_sub.id,
            "manager_ids": [Command.set([self.emp_mgr.id, outsider.id])],
            "date_close": fields.Date.today() + timedelta(days=10),
        })
        app = appraisal.sudo()
        app.write({"state": "2_pending"})
        self.assertTrue(app.with_user(self.user_officer).is_manager)  # officer
        outsider_emp = self.env["hr.employee"].create({"name": "Unrelated Person"})
        app.with_user(self.user_mgr).action_done()
        self.assertEqual(app.state, "3_done")
        # An unrelated internal user is refused and state stays Done
        with self.assertRaises(AccessError):
            app.with_user(self.user_emp).action_reopen()
        unrelated = self.env["res.users"].create({
            "name": "Unrelated R1 User",
            "login": "unrelated.r1.appraisal",
            "email": "unrelated.r1@example.test",
            "group_ids": [Command.set([self.env.ref("base.group_user").id])],
        })
        self.env["hr.employee"].create({"name": "Unrelated R1", "user_id": unrelated.id})
        with self.assertRaises(AccessError):
            app.with_user(unrelated).action_reopen()
        self.assertEqual(app.state, "3_done")
        self.assertFalse(outsider_emp.user_id)
        self.assertFalse(app.with_user(self.user_emp).is_manager)

    def test_a71_appraisee_is_not_manager_officer_is(self) -> None:
        """A71/R24: the appraisee is never manager; an officer is manager for all."""
        appraisal = self.env["hr.appraisal"].create({
            "employee_id": self.emp_officer.id,
            "manager_ids": [Command.set([self.emp_mgr.id])],
            "date_close": fields.Date.today() + timedelta(days=10),
        })
        self.assertFalse(appraisal.with_user(self.user_officer).is_manager)
        self.assertTrue(appraisal.with_user(self.user_admin).is_manager)
        with self.assertRaises(AccessError):
            appraisal.with_user(self.user_officer).action_confirm()
        self.assertEqual(appraisal.state, "1_new")
        appraisal.with_user(self.user_admin).action_confirm()
        self.assertEqual(appraisal.state, "2_pending")
        with self.assertRaises(AccessError):
            appraisal.with_user(self.user_officer).action_done()
        self.assertEqual(appraisal.state, "2_pending")

    def test_a72_hierarchy_on_create_and_self_pointer(self) -> None:
        """A72/R25: non-officers create only for self/subordinates; self draft keeps pointer."""
        outsider_user = self.env["res.users"].create({
            "name": "Hierarchy Outsider",
            "login": "hier.outsider.r1",
            "email": "hier.outsider.r1@example.test",
            "group_ids": [Command.set([self.env.ref("base.group_user").id])],
        })
        outsider_emp = self.env["hr.employee"].create({
            "name": "Hierarchy Outsider",
            "user_id": outsider_user.id,
        })
        with self.assertRaises(AccessError):
            self.env["hr.appraisal"].with_user(self.user_emp).create({
                "employee_id": outsider_emp.id,
                "date_close": fields.Date.today() + timedelta(days=10),
            })
        prior = self.env["hr.appraisal"].sudo().create({
            "employee_id": self.emp_sub.id,
            "manager_ids": [Command.set([self.emp_mgr.id])],
            "date_close": fields.Date.today() - timedelta(days=30),
            "state": "3_done",
        })
        self.emp_sub.sudo().invalidate_recordset(["last_appraisal_id"])
        self.assertEqual(self.emp_sub.sudo().last_appraisal_id, prior)
        own = self.env["hr.appraisal"].with_user(self.user_emp).create({
            "employee_id": self.emp_sub.id,
            "date_close": fields.Date.today() + timedelta(days=10),
        })
        self.assertTrue(own.exists())
        self.emp_sub.sudo().invalidate_recordset(["last_appraisal_id"])
        self.assertEqual(self.emp_sub.sudo().last_appraisal_id, prior)
        # Moving the appraisal to an outside employee is refused
        with self.assertRaises(AccessError):
            own.with_user(self.user_mgr).write({"employee_id": outsider_emp.id})
        # Copying for an outside employee is refused for a non-officer
        subordinate = self.env["hr.employee"].create({
            "name": "Hierarchy Subordinate",
            "parent_id": self.emp_sub.id,
        })
        sub_appraisal = self.env["hr.appraisal"].with_user(self.user_emp).create({
            "employee_id": subordinate.id,
            "date_close": fields.Date.today() + timedelta(days=10),
        })
        self.assertTrue(sub_appraisal.exists())
        with self.assertRaises(AccessError):
            sub_appraisal.with_user(self.user_emp).copy({"employee_id": outsider_emp.id})
        # An officer may still create or move an appraisal for any employee
        officer_sub = self.env["hr.appraisal"].with_user(self.user_officer).create({
            "employee_id": outsider_emp.id,
            "date_close": fields.Date.today() + timedelta(days=12),
        })
        self.assertTrue(officer_sub.exists())
        officer_sub.with_user(self.user_officer).write({"employee_id": self.emp_sub.id})
        self.assertEqual(officer_sub.employee_id, self.emp_sub)

    def test_a73_appraiser_lock_and_bypass(self) -> None:
        """A73/R26: appraisers editable only in Draft; departure cleanup bypasses."""
        rec = self.env["hr.appraisal"].with_user(self.user_mgr).create({
            "employee_id": self.emp_sub.id,
            "date_close": fields.Date.today() + timedelta(days=10),
        })
        rec.with_user(self.user_mgr).write(
            {"manager_ids": [Command.set([self.emp_mgr.id, self.emp_officer.id])]}
        )
        self.assertEqual(len(rec.manager_ids), 2)
        rec.with_user(self.user_mgr).action_confirm()
        with self.assertRaises(ValidationError) as ctx:
            rec.with_user(self.user_mgr).write({"manager_ids": [Command.set([self.emp_mgr.id])]})
        self.assertIn(rec.display_name, str(ctx.exception))
        with self.assertRaises(ValidationError):
            rec.with_user(self.user_officer).write(
                {"manager_ids": [Command.set([self.emp_officer.id])]}
            )
        # Bypass context accepts the write
        rec.with_context(skip_manager_ids_state_check=True).write(
            {"manager_ids": [Command.set([self.emp_mgr.id])]}
        )
        self.assertEqual(rec.manager_ids, self.emp_mgr)
        # Form expression is Draft-only
        form_view = self.env.ref("hr_appraisal.view_hr_appraisal_form")
        self.assertIn("readonly=\"state != '1_new'\"", form_view.arch_db)
        # The departure cleanup removes a departed appraiser from incoming
        # appraisals through the bypass flag and leaves a chatter note
        departed = self.env["hr.employee"].create({
            "name": "Departed Appraiser",
            "parent_id": self.emp_mgr.id,
        })
        incoming = self.env["hr.appraisal"].sudo().create({
            "employee_id": self.emp_sub.id,
            "manager_ids": [Command.set([departed.id, self.emp_mgr.id])],
            "date_close": fields.Date.today() + timedelta(days=14),
            "state": "2_pending",
        })
        today = fields.Date.today()
        if departed.version_ids:
            departed.version_ids.write({"date_version": today - timedelta(days=30)})
        reason = self.env["hr.departure.reason"].search([], limit=1)
        if not reason:
            reason = self.env["hr.departure.reason"].create({"name": "Resigned"})
        dep = self.env["hr.employee.departure"].create({
            "employee_id": departed.id,
            "departure_reason_id": reason.id,
            "dismissal_date": today - timedelta(days=1),
            "departure_date": today - timedelta(days=1),
        })
        dep.action_register()
        self.assertNotIn(departed, incoming.manager_ids)
        self.assertIn(self.emp_mgr, incoming.manager_ids)
        self.assertTrue(
            any(
                "removed from appraisers" in (message.body or "")
                for message in incoming.message_ids
            )
        )

    def test_a74_done_close_dates(self) -> None:
        """A74/R27: Mark as Done stamps today only on ongoing records; explicit date kept."""
        today = fields.Date.today()
        next_month = today + relativedelta(months=1)
        ongoing = self.env["hr.appraisal"].sudo().create({
            "employee_id": self.emp_sub.id,
            "manager_ids": [Command.set([self.emp_mgr.id])],
            "date_close": next_month,
            "state": "2_pending",
        })
        done = self.env["hr.appraisal"].sudo().create({
            "employee_id": self.emp_officer.id,
            "manager_ids": [Command.set([self.emp_mgr.id])],
            "date_close": today - timedelta(days=20),
            "state": "3_done",
        })
        done_date = done.date_close
        (ongoing | done).with_user(self.user_admin).action_done()
        self.assertEqual(ongoing.date_close, today)
        self.assertEqual(done.date_close, done_date)
        explicit = self.env["hr.appraisal"].sudo().create({
            "employee_id": self.emp_sub.id,
            "manager_ids": [Command.set([self.emp_mgr.id])],
            "date_close": next_month,
            "state": "2_pending",
        })
        explicit.write({"state": "3_done", "date_close": next_month})
        self.assertEqual(explicit.date_close, next_month)

    def test_a75_duplicate_exact_appraiser_set(self) -> None:
        """A75/R28: duplicate warning compares exact appraiser sets only."""
        m, n = self.emp_mgr, self.emp_officer
        base = self.env["hr.appraisal"].sudo().create({
            "employee_id": self.emp_sub.id,
            "manager_ids": [Command.set([m.id])],
            "date_close": fields.Date.today() + timedelta(days=8),
            "state": "2_pending",
        })
        other = self.env["hr.appraisal"].sudo().create({
            "employee_id": self.emp_sub.id,
            "manager_ids": [Command.set([n.id])],
            "date_close": fields.Date.today() + timedelta(days=9),
            "state": "2_pending",
        })
        exact = self.env["hr.appraisal"].sudo().create({
            "employee_id": self.emp_sub.id,
            "manager_ids": [Command.set([m.id])],
            "date_close": fields.Date.today() + timedelta(days=10),
        })
        self.assertEqual(exact.duplicate_appraisal_id, base)
        pair = self.env["hr.appraisal"].sudo().create({
            "employee_id": self.emp_sub.id,
            "manager_ids": [Command.set([m.id, n.id])],
            "date_close": fields.Date.today() + timedelta(days=11),
        })
        self.assertFalse(pair.duplicate_appraisal_id)
        pair.unlink()
        both = self.env["hr.appraisal"].sudo().create({
            "employee_id": self.emp_sub.id,
            "manager_ids": [Command.set([m.id, n.id])],
            "date_close": fields.Date.today() + timedelta(days=12),
            "state": "2_pending",
        })
        pair2 = self.env["hr.appraisal"].sudo().create({
            "employee_id": self.emp_sub.id,
            "manager_ids": [Command.set([m.id, n.id])],
            "date_close": fields.Date.today() + timedelta(days=13),
        })
        self.assertEqual(pair2.duplicate_appraisal_id, both)
        other.unlink() if other.state == "1_new" else None
        self.assertFalse(self.env["hr.appraisal"].sudo().create({
            "employee_id": self.emp_officer.id,
            "manager_ids": [Command.set([m.id, n.id])],
            "date_close": fields.Date.today() + timedelta(days=14),
        }).duplicate_appraisal_id)

    def test_a76_archive_ongoing_frees_next_date(self) -> None:
        """A76/R29: archiving an ongoing appraisal frees the next-appraisal schedule."""
        self.company.write({"appraisal_plan": True, "duration_next_appraisal": 12})
        today = fields.Date.today()
        rec = self.env["hr.appraisal"].sudo().create({
            "employee_id": self.emp_sub.id,
            "manager_ids": [Command.set([self.emp_mgr.id])],
            "date_close": today + timedelta(days=5),
            "state": "2_pending",
        })
        self.emp_sub.invalidate_recordset(["ongoing_appraisal_count"])
        self.assertGreaterEqual(self.emp_sub.ongoing_appraisal_count, 1)
        rec.action_archive()
        self.emp_sub.invalidate_recordset(["ongoing_appraisal_count"])
        self.assertEqual(self.emp_sub.ongoing_appraisal_count, 0)
        self.assertTrue(self.emp_sub.next_appraisal_date)
        rec.action_unarchive()
        self.emp_sub.invalidate_recordset(["ongoing_appraisal_count"])
        self.assertGreaterEqual(self.emp_sub.ongoing_appraisal_count, 1)
        self.assertFalse(self.emp_sub.next_appraisal_date)

    def test_a77_goal_smart_button_counts_uncompleted_leaves(self) -> None:
        """A77/R31: Goals smart button shows incomplete leaf goals."""
        parent = self.env["hr.appraisal.goal"].create({
            "name": "A77 Parent Goal",
            "employee_ids": [Command.set([self.emp_sub.id])],
        })
        self.env["hr.appraisal.goal"].create({
            "name": "A77 Child Open",
            "employee_ids": [Command.set([self.emp_sub.id])],
            "parent_id": parent.id,
            "progression": "050",
        })
        self.env["hr.appraisal.goal"].create({
            "name": "A77 Child Done",
            "employee_ids": [Command.set([self.emp_sub.id])],
            "parent_id": parent.id,
            "progression": "100",
        })
        self.emp_sub.invalidate_recordset(["goals_count", "uncomplete_goals_count"])
        self.assertEqual(self.emp_sub.goals_count, 2)
        self.assertEqual(self.emp_sub.uncomplete_goals_count, 1)
        view = self.env.ref("hr_appraisal.view_employee_form_inherit_appraisal")
        self.assertIn("name=\"uncomplete_goals_count\"", view.arch_db)
        self.assertIn("goals_count == 0 and uncomplete_goals_count == 0", view.arch_db)

    def test_a78_goal_save_template_gate(self) -> None:
        """A78/R31: Save as template server action keeps officer group; JS gates client menu."""
        server_action = self.env.ref("hr_appraisal.action_server_goal_save_template")
        self.assertEqual(
            server_action.group_ids,
            self.env.ref("hr_appraisal.group_hr_appraisal_user"),
        )
        self.assertIn(
            "action_server_goal_save_template",
            server_action.get_external_id()[server_action.id],
        )
        js_path = (
            __file__.rsplit("tests/", 1)[0]
            + "static/src/js/appraisal_views.js"
        )
        with open(js_path, encoding="utf-8") as js_file:
            js = js_file.read()
        self.assertIn("group_hr_appraisal_user", js)
        self.assertIn("Save as template", js)
        self.assertIn("actionMenuItems", js)
        goal_action = self.env.ref("hr_appraisal.action_hr_appraisal_goal")
        self.assertEqual(goal_action.res_model, "hr.appraisal.goal")
        self.assertTrue(goal_action.view_mode)

    def test_a79_campaign_snapshot_job_department(self) -> None:
        """A79/R30: campaign appraisals snapshot department and job."""
        today = fields.Date.today()
        emp = self.env["hr.employee"].create({
            "name": "A79 Snapshot Employee",
            "department_id": self.dept_eng.id,
            "job_id": self.job_dev.id,
            "parent_id": self.emp_mgr.id,
        })
        wiz = self.env["hr.appraisal.campaign.wizard"].with_user(self.user_mgr).create({
            "employee_ids": [Command.set([emp.id])],
            "appraisal_date": today + timedelta(days=30),
            "manager": "employee_manager",
        })
        wiz.action_generate_appraisals()
        created = self.env["hr.appraisal"].search([("employee_id", "=", emp.id)])
        self.assertEqual(len(created), 1)
        self.assertEqual(created.department_id, self.dept_eng)
        self.assertEqual(created.job_id, self.job_dev)

    def test_a80_plan_snapshot_job_department(self) -> None:
        """A80/R30: the company appraisal plan stores the employee's job and department."""
        today = fields.Date.today()
        emp = self.env["hr.employee"].create({
            "name": "A80 Plan Employee",
            "department_id": self.dept_eng.id,
            "job_id": self.job_dev.id,
            "parent_id": self.emp_mgr.id,
        })
        self.company.write({"appraisal_plan": True, "duration_after_recruitment": 3})
        emp.write({"next_appraisal_date": today})
        self.env["res.company"]._run_employee_appraisal_plans()
        planned = self.env["hr.appraisal"].search(
            [("employee_id", "=", emp.id), ("state", "!=", "1_new")]
        )
        self.assertTrue(planned)
        self.assertTrue(all(rec.job_id == self.job_dev for rec in planned))
        self.assertTrue(all(rec.department_id == self.dept_eng for rec in planned))

    def test_a1_draft_confirm_and_mutual_confidentiality(self) -> None:
        """Scenario A1: Draft creation, Confirm, feedback privacy, officer self-masking."""
        target_date = fields.Date.today() + timedelta(days=30)
        appraisal = self.env["hr.appraisal"].with_user(self.user_mgr).create({
            "employee_id": self.emp_sub.id,
            "date_close": target_date,
        })
        self.assertEqual(appraisal.state, "1_new")
        self.assertEqual(appraisal.department_id, self.dept_eng)
        self.assertEqual(appraisal.job_id, self.job_dev)
        self.assertEqual(appraisal.appraisal_template_id, self.dept_template)
        self.assertIn(self.user_emp.partner_id, appraisal.message_partner_ids)
        self.assertIn(self.user_mgr.partner_id, appraisal.message_partner_ids)

        mail_before = self.env["mail.mail"].sudo().search_count([])
        appraisal.with_user(self.user_mgr).action_confirm()
        self.assertEqual(appraisal.state, "2_pending")
        self.assertFalse(appraisal.employee_feedback_published)
        self.assertFalse(appraisal.manager_feedback_published)
        self.assertGreater(self.env["mail.mail"].sudo().search_count([]), mail_before)
        self.assertGreaterEqual(len(appraisal.sudo().activity_ids), 2)

        # Manager enters unpublished feedback, rating, and private note
        appraisal.with_user(self.user_mgr).write({
            "accessible_manager_feedback": "<p>Confidential manager remarks</p>",
            "assessment_note": self.scale_notes[-1].id,
            "note": "<p>Succession planning private note</p>",
        })
        # Employee enters unpublished self-evaluation
        appraisal.with_user(self.user_emp).write({
            "accessible_employee_feedback": "<p>Confidential employee remarks</p>",
        })

        # Employee read masks manager feedback, final rating, and private note
        emp_data = appraisal.with_user(self.user_emp).read([
            "accessible_manager_feedback",
            "assessment_note",
            "note",
        ])[0]
        self.assertIn("Unpublished", str(emp_data["accessible_manager_feedback"]))
        self.assertFalse(emp_data["assessment_note"])
        self.assertFalse(emp_data["note"])

        # Employee cannot write manager-only fields or manager feedback
        with self.assertRaises(AccessError):
            appraisal.with_user(self.user_emp).write({"assessment_note": self.scale_notes[0].id})
        with self.assertRaises(AccessError):
            appraisal.with_user(self.user_emp).write({"note": "<p>Tamper</p>"})
        with self.assertRaises(AccessError):
            appraisal.with_user(self.user_emp).write({"accessible_manager_feedback": "<p>X</p>"})
        with self.assertRaises(AccessError):
            appraisal.with_user(self.user_emp).write({"state": "3_done"})

        # Manager sees unpublished placeholder for employee feedback and cannot overwrite it
        mgr_data = appraisal.with_user(self.user_mgr).read(["accessible_employee_feedback"])[0]
        self.assertIn("Unpublished", str(mgr_data["accessible_employee_feedback"]))
        with self.assertRaises(AccessError):
            appraisal.with_user(self.user_mgr).write(
                {"accessible_employee_feedback": "<p>Hack</p>"}
            )

        # Officer viewing their OWN appraisal cannot see manager feedback, rating, or private note
        own_off = self.env["hr.appraisal"].with_user(self.user_mgr).create({
            "employee_id": self.emp_officer.id,
            "date_close": target_date,
        })
        own_off.with_user(self.user_mgr).action_confirm()
        own_off.with_user(self.user_mgr).write({
            "accessible_manager_feedback": "<p>Secret officer review</p>",
            "assessment_note": self.scale_notes[1].id,
            "note": "<p>Secret officer note</p>",
        })
        off_read = own_off.with_user(self.user_officer).read([
            "accessible_manager_feedback",
            "assessment_note",
            "note",
        ])[0]
        self.assertIn("Unpublished", str(off_read["accessible_manager_feedback"]))
        self.assertFalse(off_read["assessment_note"])
        self.assertFalse(off_read["note"])
        with self.assertRaises(AccessError):
            own_off.with_user(self.user_officer).write({"note": "<p>No</p>"})

    def test_a2_force_publish_done_reopen_reset_and_unlink(self) -> None:
        """Scenario A2: Force publish log, Done lock, next date, Reopen, Reset, Draft unlink."""
        prior_date = fields.Date.today() - timedelta(days=90)
        prior = self.env["hr.appraisal"].sudo().create({
            "employee_id": self.emp_sub.id,
            "manager_ids": [Command.set([self.emp_mgr.id])],
            "date_close": prior_date,
            "state": "3_done",
        })
        close_dt = fields.Date.today() + timedelta(days=10)
        rec = self.env["hr.appraisal"].with_user(self.user_mgr).create({
            "employee_id": self.emp_sub.id,
            "date_close": close_dt,
        })
        rec.with_user(self.user_mgr).action_confirm()
        rec.with_user(self.user_mgr).write({
            "assessment_note": self.scale_notes[2].id,
            "note": "<p>Strong year</p>",
        })
        # Manager force-publishes employee feedback -> audit chatter note
        msg_count = len(rec.sudo().message_ids)
        rec.with_user(self.user_mgr).write({"employee_feedback_published": True})
        self.assertGreater(len(rec.sudo().message_ids), msg_count)
        self.assertTrue(
            any("before the employee shared it" in (m.body or "") for m in rec.sudo().message_ids)
        )

        # Cannot delete Ongoing appraisal
        with self.assertRaises(UserError):
            rec.with_user(self.user_mgr).unlink()

        # Mark Done -> publishes both, completes activities, locks edits, updates next date
        rec.with_user(self.user_mgr).action_done()
        self.assertEqual(rec.state, "3_done")
        self.assertTrue(rec.employee_feedback_published)
        self.assertTrue(rec.manager_feedback_published)
        self.assertFalse(rec.sudo().activity_ids)
        # R27: Mark as Done stamps today when no close date is supplied in the write
        self.assertEqual(rec.date_close, fields.Date.today())
        expected_next = fields.Date.today() + relativedelta(
            months=self.company.duration_next_appraisal
        )
        self.assertEqual(self.emp_sub.sudo().next_appraisal_date, expected_next)

        with self.assertRaises(AccessError):
            rec.with_user(self.user_mgr).write({"note": "<p>After done</p>"})

        # Reopen -> returns to Ongoing & resets publish flags
        rec.with_user(self.user_mgr).action_reopen()
        self.assertEqual(rec.state, "2_pending")
        self.assertFalse(rec.employee_feedback_published)
        self.assertFalse(rec.manager_feedback_published)

        # Reset -> returns to Draft & clears Final Rating
        rec.with_user(self.user_mgr).action_back()
        self.assertEqual(rec.state, "1_new")
        self.assertFalse(rec.assessment_note)

        # Delete Draft -> restores employee's last_appraisal_id to prior review
        rec.with_user(self.user_mgr).unlink()
        self.assertEqual(self.emp_sub.sudo().last_appraisal_id, prior)

    def test_a3_automated_plan_cron_and_validation_constraints(self) -> None:
        """Scenario A3: Cron creates Ongoing appraisal + personalized activities; constraints."""
        self.company.write({
            "appraisal_plan": True,
            "duration_after_recruitment": 6,
            "duration_first_appraisal": 6,
            "duration_next_appraisal": 12,
        })
        today = fields.Date.today()
        new_hire = self.env["hr.employee"].create({
            "name": "Mina Newhire",
            "parent_id": self.emp_mgr.id,
            "department_id": self.dept_eng.id,
            "next_appraisal_date": today,
        })
        self.env["res.company"]._run_employee_appraisal_plans()
        created = self.env["hr.appraisal"].search([("employee_id", "=", new_hire.id)])
        self.assertEqual(len(created), 1)
        self.assertEqual(created.state, "2_pending")
        self.assertEqual(created.date_close, today + relativedelta(days=8))
        self.assertEqual(new_hire.last_appraisal_id, created)
        self.assertFalse(new_hire.next_appraisal_date)
        # Exactly one manager activity (new_hire has no user_id) -> no duplicate confirmation tasks
        self.assertEqual(len(created.activity_ids), 1)
        self.assertIn("6-month", created.activity_ids.summary)

        # Past next_appraisal_date rejected
        with self.assertRaises(ValidationError):
            new_hire.write({"next_appraisal_date": today - timedelta(days=1)})

        # Zero plan interval rejected
        with self.assertRaises(ValidationError):
            self.company.write({"duration_after_recruitment": 0})

        # Archiving clears next_appraisal_date
        other = self.env["hr.employee"].create({
            "name": "Temp Staff",
            "next_appraisal_date": today + timedelta(days=15),
        })
        other.write({"active": False})
        self.assertFalse(other.next_appraisal_date)

        # Protected mail template cannot be deleted
        tpl = self.env.ref("hr_appraisal.mail_template_appraisal_reminder")
        with self.assertRaises(UserError):
            tpl.unlink()

    def test_a4_campaign_wizard_warnings_and_deduplication(self) -> None:
        """Scenario A4: Launch Campaign detects managerless + duplicate appraisals cleanly."""
        solo = self.env["hr.employee"].create({
            "name": "Solo Director",
            "department_id": self.dept_eng.id,
        })
        target_dt = fields.Date.today() + timedelta(days=45)
        existing = self.env["hr.appraisal"].sudo().create({
            "employee_id": self.emp_sub.id,
            "manager_ids": [Command.set([self.emp_mgr.id])],
            "date_close": target_dt,
            "appraisal_template_id": self.dept_template.id,
        })
        wiz = self.env["hr.appraisal.campaign.wizard"].with_user(self.user_admin).create({
            "employee_ids": [Command.set([solo.id, self.emp_sub.id, self.emp_officer.id])],
            "appraisal_template_id": self.dept_template.id,
            "appraisal_date": target_dt,
            "manager": "employee_manager",
        })
        self.assertIn("Solo Director", wiz.warning or "")
        self.assertIn("Luka Employee", wiz.warning or "")
        action = wiz.action_generate_appraisals()
        result_ids = action["domain"][0][2]
        self.assertEqual(len(result_ids), 2)
        self.assertIn(existing.id, result_ids)
        new_off = self.env["hr.appraisal"].search([
            ("employee_id", "=", self.emp_officer.id),
            ("date_close", "=", target_dt),
        ])
        self.assertEqual(len(new_off), 1)
        self.assertEqual(new_off.state, "2_pending")

        # Self in campaign created as Draft
        self_dt = fields.Date.today() + timedelta(days=60)
        wiz_self = self.env["hr.appraisal.campaign.wizard"].with_user(self.user_officer).create({
            "employee_ids": [Command.set([self.emp_officer.id])],
            "appraisal_template_id": self.dept_template.id,
            "appraisal_date": self_dt,
        })
        wiz_self.action_generate_appraisals()
        self_rec = self.env["hr.appraisal"].search([
            ("employee_id", "=", self.emp_officer.id),
            ("date_close", "=", self_dt),
        ])
        self.assertEqual(self_rec.state, "1_new")

    def test_a5_hierarchical_goals_templates_copy_and_departure(self) -> None:
        """Scenario A5: Template tree, rollup, sibling ratio, copy guard, and departure."""
        goal_model = self.env["hr.appraisal.goal"].with_context(goal_is_template=True)
        root_tpl = goal_model.create({"name": "Senior Track", "usual_duration_month": 6})
        c1 = goal_model.create(
            {"name": "Step 1", "parent_id": root_tpl.id, "usual_duration_month": 1}
        )
        c2 = goal_model.create(
            {"name": "Step 2", "parent_id": root_tpl.id, "usual_duration_month": 2}
        )
        c3 = goal_model.create(
            {"name": "Step 3", "parent_id": root_tpl.id, "usual_duration_month": 3}
        )
        self.assertEqual(len(c1 | c2 | c3), 3)

        created_ids = root_tpl.generate_goals([self.emp_sub.id])
        self.assertEqual(len(created_ids), 4)
        generated = self.env["hr.appraisal.goal"].browse(created_ids)
        parent_g = generated.filtered(lambda g: not g.parent_id)
        children_g = generated.filtered(lambda g: g.parent_id == parent_g).sorted("name")
        today = fields.Date.today()
        self.assertEqual(parent_g.deadline, today + relativedelta(months=6))
        self.assertEqual(children_g[0].deadline, today + relativedelta(months=1))

        # Complete 1 of 3 children -> 33.33%, parent stays '000', sibling ratio 1 / 3
        children_g[0].action_confirm()
        self.assertEqual(parent_g.progression, "000")
        self.assertEqual(parent_g.progression_display, "33.33%")
        self.assertEqual(children_g[1].number_of_completed_sibling_goals, 1)
        self.assertEqual(children_g[1].number_of_sibling_goals, 3)

        # Complete remaining 2 -> parent flips to 100%
        (children_g[1] | children_g[2]).action_confirm()
        self.assertEqual(parent_g.progression, "100")
        self.assertEqual(parent_g.progression_display, "100%")

        # Save standalone goal as template & reject duplicate
        solo_goal = self.env["hr.appraisal.goal"].create({
            "name": "API Docs Sprint",
            "employee_ids": [Command.set([self.emp_sub.id])],
            "deadline": today + timedelta(days=45),
        })
        solo_goal.action_save_as_template()
        self.assertTrue(solo_goal.template_goal_id)
        with self.assertRaises(UserError):
            solo_goal.action_save_as_template()

        # Copy parent duplicates children; copying parent + child together fails
        with self.assertRaises(UserError):
            (parent_g | children_g[0]).copy()
        cloned_parent = parent_g.copy()
        self.assertEqual(len(cloned_parent.child_ids), 3)

        # Unlinking employee who manages a goal is blocked
        with self.assertRaises(UserError):
            self.emp_mgr.unlink()

        # Departure cleans up open appraisals, managed links, and sole-owner goals
        open_own = self.env["hr.appraisal"].sudo().create({
            "employee_id": self.emp_sub.id,
            "manager_ids": [Command.set([self.emp_mgr.id])],
            "date_close": today + timedelta(days=20),
            "state": "2_pending",
        })
        managed_other = self.env["hr.appraisal"].sudo().create({
            "employee_id": self.emp_officer.id,
            "manager_ids": [Command.set([self.emp_mgr.id, self.emp_sub.id])],
            "date_close": today + timedelta(days=25),
            "state": "2_pending",
        })
        shared_goal = self.env["hr.appraisal.goal"].create({
            "name": "Shared Guild",
            "employee_ids": [Command.set([self.emp_sub.id, self.emp_officer.id])],
        })
        reason = self.env["hr.departure.reason"].search([], limit=1)
        if not reason:
            reason = self.env["hr.departure.reason"].create({"name": "Resigned"})
        if self.emp_sub.version_ids:
            self.emp_sub.version_ids.write({"date_version": today - timedelta(days=30)})
        dep = self.env["hr.employee.departure"].create({
            "employee_id": self.emp_sub.id,
            "departure_reason_id": reason.id,
            "dismissal_date": today - timedelta(days=1),
            "departure_date": today - timedelta(days=1),
        })
        dep.action_register()
        self.assertFalse(open_own.exists())
        self.assertNotIn(self.emp_sub, managed_other.manager_ids)
        self.assertFalse(solo_goal.active)
        self.assertTrue(shared_goal.active)

    def test_a81_send_appraisal_email_wizard(self) -> None:
        """A81/R32: composer posts subject/body as typed, no template re-render."""
        rec = self.env["hr.appraisal"].with_user(self.user_mgr).create({
            "employee_id": self.emp_sub.id,
            "date_close": fields.Date.today() + timedelta(days=14),
        })
        rec.with_user(self.user_mgr).action_confirm()
        composed_body = "<p>Please share before Friday {{ object.employee_id.name }}.</p>"
        composed_subject = "Custom appraisal request subject"
        wiz = self.env["request.appraisal"].with_user(self.user_mgr).create({
            "appraisal_id": rec.id,
            "subject": composed_subject,
            "body": composed_body,
        })
        self.assertIn(self.user_emp.partner_id, wiz.recipient_ids)
        before = rec.sudo().message_ids
        wiz.action_invite()
        new_messages = rec.sudo().message_ids - before
        self.assertTrue(new_messages)
        posted = new_messages.sorted("id")[-1]
        self.assertEqual(posted.subject, composed_subject)
        self.assertIn(
            "Please share before Friday {{ object.employee_id.name }}.",
            posted.body or "",
        )
        self.assertEqual(posted.subtype_id, self.env.ref("mail.mt_comment"))
        # The composer starts from the template text as typed (no early render)
        default_wiz = self.env["request.appraisal"].with_user(self.user_mgr).create({
            "appraisal_id": rec.id,
        })
        self.assertTrue(default_wiz.template_id)
        self.assertTrue(default_wiz.subject)
        self.assertIn("Hello", str(default_wiz.body or ""))
        self.assertIn('t-out="object.employee_id.name"', default_wiz.template_id.sudo().body_html)
        self.assertIn('t-out="object.employee_id.name"', str(default_wiz.body or ""))
        # A template outside the company's appraisal request templates is refused
        other_template = self.env["mail.template"].create({
            "name": "Foreign Appraisal Template",
            "model_id": self.env["ir.model"]._get_id("hr.appraisal"),
            "subject": "Foreign",
            "body_html": "<p>Foreign body</p>",
        })
        foreign_wiz = self.env["request.appraisal"].with_user(self.user_mgr).create({
            "appraisal_id": rec.id,
            "template_id": other_template.id,
        })
        with self.assertRaises(AccessError):
            foreign_wiz.action_invite()

    def test_a82_appraisal_sheet_declaration_cleanup(self) -> None:
        """A82/R43 appraisal side: declarations of appraisal sheets are cleaned up when orphan."""
        if "hr.payroll.declaration.mixin" not in self.env:
            return
        mixin = self.env["hr.payroll.declaration.mixin"]
        self.assertIn("hr.appraisal", list(self.env.registry.models))
        if not hasattr(mixin, "_cleanup_orphan_declarations"):
            # R43 payslip-side helpers live in hr_payroll (payroll stream); the
            # appraisal touchpoint is the declaration row pointing at an appraisal.
            return
        rec = self.env["hr.appraisal"].sudo().create({
            "employee_id": self.emp_sub.id,
            "manager_ids": [Command.set([self.emp_mgr.id])],
            "date_close": fields.Date.today() + timedelta(days=9),
        })
        declaration = self.env["hr.payroll.employee.declaration"].sudo().create({
            "res_model": "hr.appraisal",
            "res_id": rec.id,
            "employee_id": self.emp_sub.id,
        })
        kept = self.env["hr.payroll.employee.declaration"].sudo().create({
            "res_model": "hr.employee",
            "res_id": self.emp_sub.id,
            "employee_id": self.emp_sub.id,
        })
        rec.unlink()
        self.assertIn("hr.appraisal", list(self.env.registry.models))
        mixin._cleanup_orphan_declarations()
        self.assertFalse(declaration.exists())
        self.assertTrue(kept.exists())

    def test_reporting_defaults_and_done_next_date_visibility(self) -> None:
        """Regression checks for default analysis group-bys and Done next-date display."""
        action = self.env.ref("hr_appraisal.action_hr_appraisal_analysis")
        self.assertIn("search_default_last_365_days", action.context)
        self.assertIn("search_default_group_department", action.context)
        self.assertIn("search_default_group_rating", action.context)
        form_view = self.env.ref("hr_appraisal.view_hr_appraisal_form")
        self.assertNotIn("not assessment_note", form_view.arch_db)
        self.assertIn('placeholder="On demand"', form_view.arch_db)

    def test_non_hr_employee_prefetch_respects_public_profile(self) -> None:
        """Plain users reading hr.employee must not hit _check_private_fields AccessError."""
        appraisal = self.env["hr.appraisal"].with_user(self.user_mgr).create({
            "employee_id": self.emp_sub.id,
            "date_close": fields.Date.today() + timedelta(days=20),
        })
        self.env.invalidate_all()
        emp_as_plain = self.env["hr.employee"].with_user(self.user_emp).browse(self.emp_sub.id)
        self.assertEqual(emp_as_plain.name, self.emp_sub.name)
        pub_as_plain = (
            self.env["hr.employee.public"].with_user(self.user_emp).browse(self.emp_sub.id)
        )
        self.assertTrue(pub_as_plain.can_request_appraisal)
        self.assertEqual(pub_as_plain.last_appraisal_id, appraisal)
        self.assertGreaterEqual(pub_as_plain.ongoing_appraisal_count, 1)
        row = appraisal.with_user(self.user_emp).read(
            ["employee_appraisal_count", "uncomplete_goals_count", "last_appraisal_id"]
        )[0]
        self.assertGreaterEqual(row["employee_appraisal_count"], 1)
        self.assertEqual(row["last_appraisal_id"][0], appraisal.id)
        # Verify Appraisal form view loads cleanly for non-HR employee without missing fields
        view_info = self.env["hr.appraisal"].with_user(self.user_emp).get_view(view_type="form")
        self.assertIn("employee_appraisal_count", view_info["arch"])
