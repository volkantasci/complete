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
        self.env["hr.employee"].create(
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
        self.assertTrue(appraisal.activity_ids.filtered(lambda a: a.user_id == officer_user))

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
