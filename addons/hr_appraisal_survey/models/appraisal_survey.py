# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from markupsafe import Markup
from odoo import Command, api, fields, models
from odoo.exceptions import AccessError, ValidationError


def _assert_not_appraisee(env, appraisal) -> None:
    if env.su or not appraisal:
        return
    emp_uid = appraisal.sudo().employee_id.user_id.id
    if emp_uid and emp_uid == env.uid:
        raise AccessError(
            env._(
                "Employees cannot access confidential 360 feedback results for their own appraisal."
            )
        )


def _assert_can_review_feedback(env, appraisal) -> None:
    _assert_not_appraisee(env, appraisal)
    if env.su:
        return
    is_officer = env.user.has_group("hr_appraisal.group_hr_appraisal_user")
    mgr_uids = set(appraisal.sudo().manager_ids.mapped("user_id").ids)
    if not is_officer and env.uid not in mgr_uids:
        raise AccessError(
            env._("Only assigned appraisers or appraisal officers can manage 360 feedback.")
        )


class HrAppraisalSurveyLink(models.Model):
    _inherit = "hr.appraisal"

    partner_feedback_ids = fields.Many2many(
        comodel_name="res.partner",
        relation="hr_appraisal_feedback_partner_rel",
        column1="appraisal_id",
        column2="partner_id",
        string="Invited Respondents",
        copy=False,
    )
    survey_ids = fields.Many2many(
        comodel_name="survey.survey",
        relation="hr_appraisal_survey_rel",
        column1="appraisal_id",
        column2="survey_id",
        string="Feedback Surveys",
        copy=False,
    )
    employee_feedback_ids = fields.One2many(
        comodel_name="survey.user_input",
        inverse_name="appraisal_id",
        string="Feedback Participations",
    )
    completed_survey_count = fields.Integer(
        string="Completed Feedbacks",
        compute="_compute_survey_counts",
    )
    total_survey_count = fields.Integer(
        string="Total Feedbacks",
        compute="_compute_survey_counts",
    )

    @api.depends("employee_feedback_ids.state", "employee_feedback_ids.test_entry")
    def _compute_survey_counts(self):
        for appraisal in self:
            real_inputs = appraisal.sudo().employee_feedback_ids.filtered(
                lambda r: not r.test_entry
            )
            appraisal.total_survey_count = len(real_inputs)
            appraisal.completed_survey_count = len(
                real_inputs.filtered(lambda r: r.state == "done")
            )

    def action_ask_feedback(self) -> dict:
        self.ensure_one()
        _assert_can_review_feedback(self.env, self)
        form_view = self.env.ref(
            "hr_appraisal_survey.view_appraisal_ask_feedback_form", raise_if_not_found=False
        )
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Ask Feedback"),
            "res_model": "appraisal.ask.feedback",
            "view_mode": "form",
            "views": [(form_view.id if form_view else False, "form")],
            "target": "new",
            "context": {
                "default_appraisal_id": self.id,
                "active_appraisal_id": self.id,
            },
        }

    def action_open_survey_inputs(self) -> dict:
        self.ensure_one()
        _assert_can_review_feedback(self.env, self)
        tree_view = self.env.ref(
            "hr_appraisal_survey.hr_appraisal_survey_user_input_view_tree",
            raise_if_not_found=False,
        )
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Feedback Surveys"),
            "res_model": "survey.user_input",
            "view_mode": "list,form",
            "views": [(tree_view.id if tree_view else False, "list"), (False, "form")],
            "domain": [("appraisal_id", "=", self.id), ("test_entry", "=", False)],
            "context": {
                "create": False,
                "default_appraisal_id": self.id,
                "active_appraisal_id": self.id,
            },
        }

    def action_open_all_survey_inputs(self) -> dict:
        self.ensure_one()
        _assert_can_review_feedback(self.env, self)
        inputs = self.sudo().employee_feedback_ids.filtered(lambda r: not r.test_entry)
        return inputs.with_context(
            active_appraisal_id=self.id
        ).action_open_appraisal_survey_results()

    def _notify_answer_360_feedback(self, answer):
        self.ensure_one()
        respondent = (
            answer.sudo().partner_id.display_name
            or answer.sudo().email
            or self.env._("A colleague")
        )
        print_url = answer.sudo().get_print_url()
        body = Markup("<p>%s <a href='%s' target='_blank'>%s</a></p>") % (
            self.env._(
                "%(person)s submitted the '%(survey)s' 360 feedback questionnaire.",
                person=respondent,
                survey=answer.sudo().survey_id.title,
            ),
            print_url,
            self.env._("View response"),
        )
        self.sudo().message_post(
            body=body,
            subtype_xmlid="hr_appraisal_survey.mt_360_feedback",
        )


class HrAppraisalTemplateSurvey(models.Model):
    _inherit = "hr.appraisal.template"

    survey_template_ids = fields.Many2many(
        comodel_name="survey.survey",
        relation="hr_appraisal_template_survey_rel",
        column1="template_id",
        column2="survey_id",
        string="360 Feedback",
        domain="[('survey_type', '=', 'appraisal')]",
        help="Leave blank to allow selecting any active appraisal feedback survey.",
    )


class SurveyAppraisalExtension(models.Model):
    _inherit = "survey.survey"

    survey_type = fields.Selection(
        selection_add=[("appraisal", "Appraisal")],
        ondelete={"appraisal": "set default"},
    )
    appraisal_manager_user_ids = fields.Many2many(
        "res.users",
        "survey_appraisal_manager_user_rel",
        "survey_id",
        "user_id",
        string="Appraisal Managers",
        compute="_compute_appraisal_manager_user_ids",
        store=True,
    )

    @api.depends("user_input_ids.appraisal_id.manager_ids.user_id")
    def _compute_appraisal_manager_user_ids(self) -> None:
        for survey in self:
            if survey.survey_type != "appraisal":
                survey.appraisal_manager_user_ids = self.env["res.users"]
                continue
            appraisals = survey.sudo().user_input_ids.mapped("appraisal_id")
            survey.appraisal_manager_user_ids = appraisals.mapped("manager_ids.user_id")

    def _compute_allowed_survey_types(self):
        super()._compute_allowed_survey_types()
        can_appraisal = self.env.user.has_group("hr_appraisal.group_hr_appraisal_user")
        if can_appraisal:
            for survey in self:
                current = list(survey.allowed_survey_types or [])
                if "appraisal" not in current:
                    current.append("appraisal")
                    survey.allowed_survey_types = current

    @api.onchange("survey_type")
    def _onchange_survey_type(self) -> None:
        base_res = super()._onchange_survey_type()
        _ = base_res
        for survey in self:
            if survey.survey_type == "appraisal":
                survey.update(
                    {
                        "access_mode": "token",
                        "is_attempts_limited": True,
                        "attempts_limit": 1,
                        "is_time_limited": False,
                        "scoring_type": "no_scoring",
                        "certification": False,
                        "users_can_go_back": True,
                    }
                )

    def _apply_appraisal_input_domain(self, action: dict) -> dict:
        if len(self) == 1 and self.survey_type == "appraisal":
            dom = [("survey_id", "=", self.id), ("test_entry", "=", False)]
            if not self.env.su:
                dom.append(("appraisal_id.employee_id.user_id", "!=", self.env.uid))
            action["domain"] = dom
        return action

    def action_survey_user_input(self) -> dict:
        window = super().action_survey_user_input()
        return self._apply_appraisal_input_domain(window)

    def action_survey_user_input_completed(self):
        action = super().action_survey_user_input_completed()
        return self._apply_appraisal_input_domain(action)

    def get_formview_id(self, access_uid=None):
        if (
            len(self) == 1
            and self.sudo().survey_type == "appraisal"
            and not self.env.context.get("survey_full_form")
        ):
            view = self.env.ref(
                "hr_appraisal_survey.survey_survey_view_form_appraisal",
                raise_if_not_found=False,
            )
            if view:
                return view.id
        return super().get_formview_id(access_uid=access_uid)


class SurveyUserInputAppraisal(models.Model):
    _inherit = "survey.user_input"

    appraisal_id = fields.Many2one(
        comodel_name="hr.appraisal",
        string="Appraisal",
        index="btree_not_null",
        ondelete="cascade",
    )
    requested_by = fields.Many2one(
        comodel_name="res.users",
        string="Requested By",
        related="create_uid",
        store=True,
        readonly=True,
    )

    def action_open_survey_inputs(self) -> dict:
        self.ensure_one()
        if self.appraisal_id:
            _assert_not_appraisee(self.env, self.appraisal_id)
        return {
            "type": "ir.actions.act_url",
            "url": self.sudo().get_print_url(),
            "target": "new",
        }

    def action_open_appraisal_survey_results(self) -> dict:
        inputs = self.filtered(lambda r: not r.test_entry)
        if not inputs and self.env.context.get("active_appraisal_id"):
            inputs = self.env["survey.user_input"].search(
                [
                    ("appraisal_id", "=", int(self.env.context["active_appraisal_id"])),
                    ("test_entry", "=", False),
                ]
            )
        if not inputs:
            raise ValidationError(
                self.env._("No feedback responses have been requested for this appraisal yet.")
            )
        appraisals = inputs.sudo().mapped("appraisal_id")
        if len(appraisals) != 1:
            raise ValidationError(
                self.env._("Please select feedback responses linked to a single appraisal.")
            )
        appraisal = appraisals[0]
        _assert_not_appraisee(self.env, appraisal)
        surveys = inputs.sudo().mapped("survey_id")
        if len(surveys) == 1:
            return {
                "type": "ir.actions.act_url",
                "url": f"/appraisal/{appraisal.id}/results?survey_id={surveys.id}",
                "target": "self",
            }
        form_view = self.env.ref(
            "hr_appraisal_survey.view_appraisal_select_survey_form", raise_if_not_found=False
        )
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Choose Survey"),
            "res_model": "appraisal.select.survey",
            "view_mode": "form",
            "views": [(form_view.id if form_view else False, "form")],
            "target": "new",
            "context": {"default_survey_input_ids": [Command.set(inputs.ids)]},
        }

    def action_open_all_survey_inputs(self) -> dict:
        return self.action_open_appraisal_survey_results()

    def action_ask_feedback(self) -> dict:
        if not self:
            aid = self.env.context.get("active_appraisal_id")
            if aid:
                return self.env["hr.appraisal"].browse(int(aid)).action_ask_feedback()
            raise ValidationError(self.env._("Select at least one pending invitation to resend."))
        appraisals = self.sudo().mapped("appraisal_id")
        if len(appraisals) != 1:
            raise ValidationError(
                self.env._("You can only resend feedback invitations for one appraisal at a time.")
            )
        surveys = self.sudo().mapped("survey_id")
        if len(surveys) != 1:
            raise ValidationError(
                self.env._(
                    "You can only resend feedback invitations sharing the same survey template."
                )
            )
        appraisal = appraisals[0]
        _assert_can_review_feedback(self.env, appraisal)
        today = fields.Date.context_today(self)
        deadlines = [fields.Date.to_date(dt) for dt in self.mapped("deadline") if dt]
        chosen_deadline = (
            max(min(deadlines), today) if deadlines else max(appraisal.date_close, today)
        )
        form_view = self.env.ref(
            "hr_appraisal_survey.view_appraisal_ask_feedback_form", raise_if_not_found=False
        )
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Ask Feedback"),
            "res_model": "appraisal.ask.feedback",
            "view_mode": "form",
            "views": [(form_view.id if form_view else False, "form")],
            "target": "new",
            "context": {
                "default_appraisal_id": appraisal.id,
                "default_survey_template_id": surveys.id,
                "default_partner_ids": [Command.set(self.sudo().mapped("partner_id").ids)],
                "default_deadline": fields.Date.to_string(chosen_deadline),
            },
        }

    def _mark_done(self):
        outcome = super()._mark_done()
        for answer in self.sudo():
            if answer.appraisal_id and not answer.test_entry:
                answer.appraisal_id._notify_answer_360_feedback(answer)
        return outcome


class SurveyQuestionAnswerAppraisal(models.Model):
    _inherit = "survey.question.answer"

    survey_id = fields.Many2one(
        comodel_name="survey.survey",
        related="question_id.survey_id",
        store=True,
        readonly=True,
    )
