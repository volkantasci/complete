# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from datetime import datetime, time

from markupsafe import Markup
from odoo import Command, api, fields, models
from odoo.exceptions import UserError


def _resolve_allowed_appraisal_surveys(env, appraisal):
    configured = (
        appraisal.sudo()
        .appraisal_template_id.survey_template_ids.filtered("active")
        .filtered(lambda survey: bool(survey.question_ids))
    )
    if configured:
        return configured
    return (
        env["survey.survey"]
        .sudo()
        .search([("survey_type", "=", "appraisal"), ("active", "=", True)], order="id asc")
        .filtered(lambda survey: bool(survey.question_ids))
    )


class CompleteAskFeedbackWizard(models.TransientModel):
    _name = "appraisal.ask.feedback"
    _description = "Ask 360 Appraisal Feedback Wizard"
    _inherit = ["mail.composer.mixin", "hr.mixin"]

    def _default_appraisal_id(self) -> int | bool:
        ctx = self.env.context
        if ctx.get("default_appraisal_id"):
            return int(ctx["default_appraisal_id"])
        if ctx.get("active_model") == "hr.appraisal" and ctx.get("active_id"):
            return int(ctx["active_id"])
        return False

    def _default_template_id(self):
        return self.env.ref(
            "hr_appraisal_survey.mail_template_appraisal_ask_feedback",
            raise_if_not_found=False,
        )

    appraisal_id = fields.Many2one(
        comodel_name="hr.appraisal",
        string="Appraisal",
        required=True,
        default=_default_appraisal_id,
    )
    employee_id = fields.Many2one(
        comodel_name="hr.employee",
        related="appraisal_id.employee_id",
        string="Employee",
        readonly=True,
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        related="appraisal_id.company_id",
        string="Company",
        readonly=True,
    )
    template_id = fields.Many2one(default=_default_template_id)
    attachment_ids = fields.Many2many(
        comodel_name="ir.attachment",
        relation="appraisal_ask_feedback_attachment_rel",
        column1="wizard_id",
        column2="attachment_id",
        string="Attachments",
    )
    author_id = fields.Many2one(
        comodel_name="res.partner",
        string="Author",
        default=lambda wiz: wiz.env.user.partner_id,
    )
    allowed_survey_template_ids = fields.Many2many(
        comodel_name="survey.survey",
        compute="_compute_allowed_survey_template_ids",
        compute_sudo=True,
        string="Allowed Surveys",
    )
    survey_template_id = fields.Many2one(
        comodel_name="survey.survey",
        string="Survey Template",
        required=True,
        compute="_compute_survey_template_id",
        compute_sudo=True,
        store=True,
        readonly=False,
        domain="[('id', 'in', allowed_survey_template_ids)]",
    )
    partner_ids = fields.Many2many(
        comodel_name="res.partner",
        string="Recipients",
        required=True,
    )
    deadline = fields.Date(
        string="Answer Deadline",
        required=True,
        compute="_compute_deadline",
        store=True,
        readonly=False,
    )
    user_body = fields.Html(string="Optional comment")

    @api.depends("template_id")
    def _compute_render_model(self):
        self.render_model = "survey.user_input"

    @api.depends("appraisal_id", "appraisal_id.appraisal_template_id.survey_template_ids")
    def _compute_allowed_survey_template_ids(self) -> None:
        # Allowed surveys are read with elevated access so the selector works
        # for managers without survey rights; the field value is returned
        # with the caller's normal access.
        for wiz in self:
            if wiz.appraisal_id:
                wiz.allowed_survey_template_ids = _resolve_allowed_appraisal_surveys(
                    self.env, wiz.appraisal_id
                )
            else:
                wiz.allowed_survey_template_ids = (
                    self.env["survey.survey"]
                    .sudo()
                    .search([("survey_type", "=", "appraisal"), ("active", "=", True)])
                    .filtered(lambda survey: bool(survey.question_ids))
                )

    @api.depends("allowed_survey_template_ids")
    def _compute_survey_template_id(self) -> None:
        for wiz in self:
            allowed = wiz.allowed_survey_template_ids
            if wiz.survey_template_id and wiz.survey_template_id in allowed:
                continue
            wiz.survey_template_id = allowed[:1]

    @api.depends("appraisal_id.date_close")
    def _compute_deadline(self):
        today = fields.Date.context_today(self)
        for wiz in self:
            if wiz.deadline:
                continue
            close_date = wiz.appraisal_id.date_close if wiz.appraisal_id else today
            wiz.deadline = max(close_date or today, today)

    @api.depends("employee_id", "survey_template_id", "template_id")
    def _compute_subject(self):
        for wiz in self:
            emp_name = wiz.employee_id.sudo().name if wiz.employee_id else ""
            if emp_name:
                wiz.subject = self.env._("Feedback request for %s", emp_name)
            elif wiz.survey_template_id:
                wiz.subject = wiz.survey_template_id.title
            else:
                wiz.subject = self.env._("360 Feedback Request")

    def _prepare_survey_answers(self, partners) -> object:
        self.ensure_one()
        self.survey_template_id.sudo().check_validity()
        today = fields.Date.context_today(self)
        if not self.deadline or self.deadline < today:
            raise UserError(self.env._("Choose an answer deadline on or after today."))
        cutoff_dt = datetime.combine(self.deadline, time(23, 59, 59))
        InputModel = self.env["survey.user_input"].sudo()
        to_dispatch = InputModel.browse()

        for partner in partners:
            existing = InputModel.search(
                [
                    ("appraisal_id", "=", self.appraisal_id.id),
                    ("survey_id", "=", self.survey_template_id.id),
                    ("partner_id", "=", partner.id),
                    ("test_entry", "=", False),
                ],
                limit=1,
            )
            if existing:
                if existing.state == "done":
                    continue
                if existing.deadline != cutoff_dt:
                    existing.write({"deadline": cutoff_dt})
                    to_dispatch |= existing
                else:
                    to_dispatch |= existing
            else:
                created = self.survey_template_id.sudo()._create_answer(
                    partner=partner,
                    email=partner.email or False,
                    check_attempts=False,
                    deadline=cutoff_dt,
                    appraisal_id=self.appraisal_id.id,
                )
                to_dispatch |= created
        return to_dispatch

    def _send_mail(self, answer):
        self.ensure_one()
        partner = answer.sudo().partner_id
        email_to = (partner.email or answer.sudo().email or "").strip()
        if not email_to:
            return False
        base_url = self.env["ir.config_parameter"].sudo().get_str("web.base.url", "").rstrip("/")
        start_url = f"{base_url}{answer.sudo().get_start_url()}"
        emp_name = self.employee_id.sudo().name
        sender_name = (self.author_id or self.env.user.partner_id).display_name
        deadline_str = fields.Date.to_string(self.deadline)
        comment_block = (
            Markup("<div class='my-2'>%s</div>") % Markup(self.user_body)
            if self.user_body
            else Markup("")
        )
        subject = self.subject or self.env._("Feedback request for %s", emp_name)
        body_html = Markup(
            "<p>Hello %(recipient)s,</p>"
            "<p>%(sender)s invited you to share 360 feedback for <strong>%(emp)s</strong> "
            "before <strong>%(due)s</strong>.</p>"
            "%(note)s"
            "<p><a href='%(url)s' style='display:inline-block;padding:8px 16px;"
            "background:#714B67;color:#ffffff;text-decoration:none;border-radius:4px;'>"
            "Open Feedback Survey</a></p>"
        ) % {
            "recipient": partner.display_name,
            "sender": sender_name,
            "emp": emp_name,
            "due": deadline_str,
            "note": comment_block,
            "url": start_url,
        }
        mail = (
            self.env["mail.mail"]
            .sudo()
            .create(
                {
                    "subject": subject,
                    "email_from": self.author_id.email_formatted
                    or self.env.user.email_formatted
                    or False,
                    "email_to": email_to,
                    "recipient_ids": [Command.link(partner.id)],
                    "body_html": body_html,
                    "attachment_ids": [Command.set(self.attachment_ids.ids)],
                    "model": "hr.appraisal",
                    "res_id": self.appraisal_id.id,
                    "auto_delete": False,
                }
            )
        )
        mail.send()
        return mail

    def _schedule_officer_todos(self, answers):
        todo_type = self.env.ref("mail.mail_activity_data_todo", raise_if_not_found=False)
        appraisal_su = self.appraisal_id.sudo()
        summary = self.env._("Provide 360 feedback for %s", appraisal_su.employee_id.name)
        for ans in answers.sudo():
            employees = ans.partner_id.sudo().employee_ids
            for employee in employees[:1]:
                officer = employee.user_id
                if (
                    not officer
                    or officer.share
                    or not officer.has_group("hr_appraisal.group_hr_appraisal_user")
                ):
                    continue
                already = appraisal_su.activity_ids.filtered(
                    lambda act, uid=officer.id, s=summary: (
                        act.user_id.id == uid and act.summary == s
                    )
                )
                if already:
                    already.write({"date_deadline": self.deadline})
                else:
                    appraisal_su.activity_schedule(
                        activity_type_id=todo_type.id if todo_type else False,
                        summary=summary,
                        user_id=officer.id,
                        date_deadline=self.deadline,
                    )

    def action_send(self):
        self.ensure_one()
        if not self.partner_ids:
            raise UserError(self.env._("Add at least one recipient to request feedback."))
        allowed = _resolve_allowed_appraisal_surveys(self.env, self.appraisal_id)
        if allowed and self.survey_template_id not in allowed:
            raise UserError(
                self.env._("Selected survey template is not enabled on this appraisal template.")
            )
        answers = self._prepare_survey_answers(self.partner_ids)
        for ans in answers:
            self._send_mail(ans)
        self._schedule_officer_todos(answers)
        self.appraisal_id.sudo().write(
            {
                "partner_feedback_ids": [Command.link(p.id) for p in self.partner_ids],
                "survey_ids": [Command.link(self.survey_template_id.id)],
            }
        )
        self.survey_template_id.sudo()._compute_appraisal_manager_user_ids()
        return {"type": "ir.actions.act_window_close"}

    def action_save_as_template(self):
        self.ensure_one()
        model_id = self.env["ir.model"]._get_id("survey.user_input")
        tpl = self.env["mail.template"].create(
            {
                "name": self.subject or self.env._("Custom 360 Feedback Invitation"),
                "model_id": model_id,
                "subject": self.subject,
                "body_html": self.user_body or self.body or "",
                "attachment_ids": [Command.set(self.attachment_ids.ids)],
            }
        )
        self.template_id = tpl
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "new",
        }


class CompleteSelectSurveyWizard(models.TransientModel):
    _name = "appraisal.select.survey"
    _description = "Choose Appraisal Feedback Survey"

    survey_input_ids = fields.Many2many(
        comodel_name="survey.user_input",
        string="Feedback Responses",
        required=True,
    )
    allowed_survey_template_ids = fields.Many2many(
        comodel_name="survey.survey",
        compute="_compute_allowed_survey_template_ids",
        string="Available Surveys",
    )
    survey_template_id = fields.Many2one(
        comodel_name="survey.survey",
        string="Survey",
        required=True,
        compute="_compute_survey_template_id",
        store=True,
        readonly=False,
        domain="[('id', 'in', allowed_survey_template_ids)]",
    )

    @api.depends("survey_input_ids.survey_id")
    def _compute_allowed_survey_template_ids(self) -> None:
        for wiz in self:
            wiz.allowed_survey_template_ids = wiz.survey_input_ids.sudo().mapped("survey_id")

    @api.depends("allowed_survey_template_ids")
    def _compute_survey_template_id(self) -> None:
        for wiz in self:
            allowed = wiz.allowed_survey_template_ids
            if wiz.survey_template_id and wiz.survey_template_id in allowed:
                continue
            wiz.survey_template_id = allowed[:1]

    def action_see_results(self):
        self.ensure_one()
        appraisal = self.survey_input_ids.sudo().mapped("appraisal_id")[:1]
        if not appraisal:
            raise UserError(self.env._("No appraisal is linked to the selected responses."))
        return {
            "type": "ir.actions.act_url",
            "url": f"/appraisal/{appraisal.id}/results?survey_id={self.survey_template_id.id}",
            "target": "self",
        }
