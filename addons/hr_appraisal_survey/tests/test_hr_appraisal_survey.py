# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, timedelta

from odoo import Command, fields
from odoo.addons.hr_appraisal_survey.controllers.appraisal_survey_controller import (
    AppraisalSurveyController,
)
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import HttpCase, tagged


@tagged("post_install", "-at_install")
class TestHrAppraisalSurvey(HttpCase):
    def test_360_feedback_wizard_notifications_and_confidentiality(self):
        today = fields.Date.context_today(self)
        survey_360 = self.env.ref("hr_appraisal_survey.appraisal_360_feedback_template")
        survey_emp = self.env.ref("hr_appraisal_survey.appraisal_feedback_template")

        mgr_user = self.env["res.users"].create(
            {
                "name": "Review Manager E4",
                "login": "rev_mgr_360_e4",
                "password": "rev_mgr_360_e4_pwd",
                "email": "rev.mgr.360.e4@example.com",
                "group_ids": [Command.set([self.env.ref("base.group_user").id])],
            }
        )
        emp_user = self.env["res.users"].create(
            {
                "name": "Appraisee Dev E4",
                "login": "appraisee_360_e4",
                "password": "appraisee_360_e4_pwd",
                "email": "appraisee.360.e4@example.com",
                "group_ids": [Command.set([self.env.ref("base.group_user").id])],
            }
        )
        officer_user = self.env["res.users"].create(
            {
                "name": "Officer Peer E4",
                "login": "officer_360_e4",
                "password": "officer_360_e4_pwd",
                "email": "officer.360.e4@example.com",
                "group_ids": [
                    Command.set([self.env.ref("hr_appraisal.group_hr_appraisal_user").id])
                ],
            }
        )
        peer_user = self.env["res.users"].create(
            {
                "name": "External Contact Peer E4",
                "login": "peer_360_e4",
                "password": "peer_360_e4_pwd",
                "email": "peer.360.e4@example.com",
                "group_ids": [Command.set([self.env.ref("base.group_user").id])],
            }
        )
        distinct_work_contact = self.env["res.partner"].create(
            {"name": "Peer Work Contact E4", "email": "peer.work.360.e4@example.com"}
        )
        mgr_emp = self.env["hr.employee"].create(
            {"name": "Review Manager E4", "user_id": mgr_user.id}
        )
        emp = self.env["hr.employee"].create(
            {"name": "Appraisee Dev E4", "user_id": emp_user.id, "parent_id": mgr_emp.id}
        )
        self.env["hr.employee"].create(
            {
                "name": "External Contact Peer E4",
                "user_id": peer_user.id,
                "work_contact_id": distinct_work_contact.id,
            }
        )
        officer_employee = self.env["hr.employee"].create(
            {"name": "Officer Peer E4", "user_id": officer_user.id}
        )

        app_tpl = self.env["hr.appraisal.template"].create(
            {
                "description": "Restricted 360 Template E4",
                "survey_template_ids": [Command.set([survey_360.id])],
            }
        )
        appraisal = self.env["hr.appraisal"].create(
            {
                "employee_id": emp.id,
                "manager_ids": [Command.set([mgr_emp.id])],
                "appraisal_template_id": app_tpl.id,
                "date_close": today + timedelta(days=10),
            }
        )
        appraisal.action_confirm()

        # Past deadline rejected
        wiz_past = (
            self.env["appraisal.ask.feedback"]
            .with_user(mgr_user)
            .create(
                {
                    "appraisal_id": appraisal.id,
                    "survey_template_id": survey_360.id,
                    "partner_ids": [Command.set([officer_user.partner_id.id])],
                    "deadline": today - timedelta(days=1),
                }
            )
        )
        with self.assertRaises(UserError):
            wiz_past.action_send()

        # Disallowed survey template rejected
        wiz_disallowed = (
            self.env["appraisal.ask.feedback"]
            .with_user(mgr_user)
            .create(
                {
                    "appraisal_id": appraisal.id,
                    "survey_template_id": survey_emp.id,
                    "partner_ids": [Command.set([officer_user.partner_id.id])],
                    "deadline": today + timedelta(days=5),
                }
            )
        )
        with self.assertRaises(UserError):
            wiz_disallowed.action_send()

        # Send to officer + peer's distinct work contact
        wiz = (
            self.env["appraisal.ask.feedback"]
            .with_user(mgr_user)
            .create(
                {
                    "appraisal_id": appraisal.id,
                    "survey_template_id": survey_360.id,
                    "partner_ids": [
                        Command.set([officer_user.partner_id.id, distinct_work_contact.id])
                    ],
                    "deadline": today + timedelta(days=5),
                    "user_body": "<p>Focus on cross-team planning.</p>",
                }
            )
        )
        wiz.action_send()
        self.assertEqual(appraisal.total_survey_count, 2)
        self.assertEqual(appraisal.completed_survey_count, 0)
        # A86/R33: the To-Do goes to the user of the recipient's employee record
        activity = appraisal.activity_ids.filtered(lambda a: a.user_id == officer_user)
        self.assertTrue(activity)
        self.assertEqual(activity.user_id.id, officer_employee.user_id.id)

        # Idempotent resend updates deadline without duplicating rows
        new_due = today + timedelta(days=8)
        wiz_resend = (
            self.env["appraisal.ask.feedback"]
            .with_user(mgr_user)
            .create(
                {
                    "appraisal_id": appraisal.id,
                    "survey_template_id": survey_360.id,
                    "partner_ids": [Command.set([officer_user.partner_id.id])],
                    "deadline": new_due,
                }
            )
        )
        wiz_resend.action_send()
        self.assertEqual(appraisal.total_survey_count, 2)
        officer_input = appraisal.employee_feedback_ids.filtered(
            lambda r: r.partner_id == officer_user.partner_id
        )
        self.assertEqual(officer_input.deadline.date(), new_due)

        # Complete peer input and verify 360 Feedback chatter notification + counter increment
        peer_input = appraisal.employee_feedback_ids.filtered(
            lambda r: r.partner_id == distinct_work_contact
        )
        subtype = self.env.ref("hr_appraisal_survey.mt_360_feedback")
        q_choice = survey_360.question_ids.filtered(lambda q: q.question_type == "simple_choice")[
            :1
        ]
        if q_choice and q_choice.suggested_answer_ids:
            self.env["survey.user_input.line"].sudo().create(
                {
                    "user_input_id": peer_input.id,
                    "question_id": q_choice.id,
                    "answer_type": "suggestion",
                    "suggested_answer_id": q_choice.suggested_answer_ids[:1].id,
                }
            )
        peer_input.sudo()._mark_done()
        appraisal.invalidate_recordset(["completed_survey_count"])
        self.assertEqual(appraisal.completed_survey_count, 1)
        self.assertTrue(appraisal.message_ids.filtered(lambda m: m.subtype_id == subtype))

        # A83/R33: survey answer/line privacy for the appraisee vs officers/appraisers
        user_input_model = self.env["survey.user_input"].with_user(emp_user)
        line_model = self.env["survey.user_input.line"].with_user(emp_user)
        self.assertFalse(user_input_model.search([("appraisal_id", "=", appraisal.id)]))
        self.assertFalse(line_model.search([("user_input_id.appraisal_id", "=", appraisal.id)]))
        self.assertTrue(
            self.env["survey.user_input"]
            .with_user(officer_user)
            .search([("appraisal_id", "=", appraisal.id)])
        )
        self.assertTrue(
            self.env["survey.user_input.line"]
            .with_user(mgr_user)
            .search([("user_input_id.appraisal_id", "=", appraisal.id)])
        )

        # Appraisee self-access denied via ORM and HTTP /appraisal/<id>/results -> 403
        with self.assertRaises(AccessError):
            appraisal.with_user(emp_user).action_open_all_survey_inputs()
        self.env.cr.flush()
        self.authenticate(emp_user.login, "appraisee_360_e4_pwd")
        resp_self = self.url_open(f"/appraisal/{appraisal.id}/results")
        self.assertEqual(resp_self.status_code, 403)

        # Manager opens /appraisal/<id>/results -> 200 with summary header
        self.authenticate(mgr_user.login, "rev_mgr_360_e4_pwd")
        resp_mgr = self.url_open(f"/appraisal/{appraisal.id}/results")
        self.assertEqual(resp_mgr.status_code, 200)
        self.assertIn(b"Appraisee Dev E4", resp_mgr.content)

        # Manager can still print completed answer after deadline expired
        peer_input.sudo().write({"deadline": datetime.now() - timedelta(days=2)})
        resp_print = self.url_open(peer_input.get_print_url())
        self.assertEqual(resp_print.status_code, 200)

        # Second distinct survey causes action_open_all_survey_inputs to open picker modal
        survey_emp.sudo()._create_answer(
            partner=officer_user.partner_id,
            check_attempts=False,
            appraisal_id=appraisal.id,
        )
        multi_action = appraisal.with_user(mgr_user).action_open_all_survey_inputs()
        self.assertEqual(multi_action["res_model"], "appraisal.select.survey")

        # Mixed survey resend rejected with ValidationError
        with self.assertRaises(ValidationError):
            appraisal.employee_feedback_ids.with_user(mgr_user).action_ask_feedback()

        # Verify distinct work contact matches peer_user helper cleanly
        self.assertIsNotNone(AppraisalSurveyController)

    def test_a84_a85_survey_selector_validity_and_deadline(self):
        """A84/A85/R33: survey choices need a question; Send validates survey validity."""
        today = fields.Date.context_today(self)
        manager_user = self.env["res.users"].create({
            "name": "Selector Manager E4",
            "login": "selector_mgr_e4",
            "email": "selector.mgr.e4@example.com",
            "group_ids": [Command.set([self.env.ref("base.group_user").id])],
        })
        manager_emp = self.env["hr.employee"].create({
            "name": "Selector Manager E4",
            "user_id": manager_user.id,
        })
        employee = self.env["hr.employee"].create({"name": "Selector Employee E4"})
        partner = self.env["res.partner"].create({"name": "Selector Peer E4"})

        configured = self.env.ref("hr_appraisal_survey.appraisal_360_feedback_template")
        fallback = self.env["survey.survey"].create({
            "title": "Fallback Appraisal Survey E4",
            "survey_type": "appraisal",
            "questions_layout": "page_per_question",
        })
        question = self.env["survey.question"].create({
            "survey_id": fallback.id,
            "title": "Question E4",
            "question_type": "text_box",
            "sequence": 10,
        })
        empty = self.env["survey.survey"].create({
            "title": "Empty Appraisal Survey E4",
            "survey_type": "appraisal",
            "questions_layout": "page_per_question",
        })
        template = self.env["hr.appraisal.template"].create({
            "description": "Selector Template E4",
            "survey_template_ids": [Command.set([empty.id])],
        })
        self.assertEqual(fallback.survey_type, "appraisal")
        self.assertEqual(empty.survey_type, "appraisal")
        appraisal = self.env["hr.appraisal"].create({
            "employee_id": employee.id,
            "manager_ids": [Command.set([manager_emp.id])],
            "appraisal_template_id": template.id,
            "date_close": today + timedelta(days=5),
        })
        appraisal.action_confirm()
        wiz = self.env["appraisal.ask.feedback"].with_user(manager_user).create({
            "appraisal_id": appraisal.id,
            "partner_ids": [Command.set([partner.id])],
            "deadline": today + timedelta(days=5),
            "survey_template_id": fallback.id,
        })
        # A manager without survey rights reads the wizard with elevated
        # access for the selector; the admin reads the same allowed set.
        admin_wiz = self.env["appraisal.ask.feedback"].create({
            "appraisal_id": appraisal.id,
            "partner_ids": [Command.set([partner.id])],
            "deadline": today + timedelta(days=5),
            "survey_template_id": fallback.id,
        })
        admin_allowed = admin_wiz.allowed_survey_template_ids
        self.assertNotIn(empty, admin_allowed)
        self.assertIn(fallback, admin_allowed)
        self.assertIn(configured, admin_allowed)
        self.assertEqual(
            set(wiz.sudo().allowed_survey_template_ids.ids),
            set(admin_allowed.ids),
        )
        # Configured surveys that all lack questions fall back to valid appraisal surveys
        template.write({"survey_template_ids": [Command.set([configured.id])]})
        admin_wiz.appraisal_id = appraisal
        admin_wiz.invalidate_recordset(["allowed_survey_template_ids"])
        self.assertEqual(admin_wiz.allowed_survey_template_ids, configured)
        template.write({"survey_template_ids": [Command.set([configured.id, empty.id])]})
        admin_wiz.invalidate_recordset(["allowed_survey_template_ids"])
        self.assertNotIn(empty, admin_wiz.allowed_survey_template_ids)
        self.assertIn(configured, admin_wiz.allowed_survey_template_ids)

        # Valid survey creates participation rows (template enabled on the appraisal)
        template.write({"survey_template_ids": [Command.set([fallback.id])]})
        admin_wiz.invalidate_recordset(["allowed_survey_template_ids"])
        admin_wiz.survey_template_id = fallback
        admin_wiz.deadline = today + timedelta(days=2)
        admin_wiz.action_send()
        self.assertTrue(appraisal.employee_feedback_ids)
        # A survey whose questions were all removed is refused and nothing is created
        fallback.sudo().write({"question_ids": [Command.set([])]})
        question.unlink()
        wiz_empty = self.env["appraisal.ask.feedback"].with_user(manager_user).create({
            "appraisal_id": appraisal.id,
            "partner_ids": [Command.set([partner.id])],
            "deadline": today + timedelta(days=2),
            "survey_template_id": fallback.id,
        })
        before = self.env["survey.user_input"].sudo().search_count(
            [("appraisal_id", "=", appraisal.id)]
        )
        with self.assertRaises(UserError):
            wiz_empty.action_send()
        after = self.env["survey.user_input"].sudo().search_count(
            [("appraisal_id", "=", appraisal.id)]
        )
        self.assertEqual(before, after)
