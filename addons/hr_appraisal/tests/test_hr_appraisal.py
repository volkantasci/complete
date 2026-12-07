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
        expected_next = close_dt + relativedelta(months=self.company.duration_next_appraisal)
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

    def test_send_appraisal_email_wizard(self) -> None:
        """Contextual request.appraisal wizard renders template and posts chatter message."""
        rec = self.env["hr.appraisal"].with_user(self.user_mgr).create({
            "employee_id": self.emp_sub.id,
            "date_close": fields.Date.today() + timedelta(days=14),
        })
        rec.with_user(self.user_mgr).action_confirm()
        wiz = self.env["request.appraisal"].with_user(self.user_mgr).create({
            "appraisal_id": rec.id,
            "user_body": "<p>Please share before Friday.</p>",
        })
        self.assertIn(self.user_emp.partner_id, wiz.recipient_ids)
        self.assertNotIn("{{", wiz.subject or "")
        self.assertNotIn("{{", wiz.body or "")
        before = len(rec.sudo().message_ids)
        wiz.action_invite()
        self.assertGreater(len(rec.sudo().message_ids), before)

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
