# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, time

from odoo import Command, api, fields, models
from odoo.exceptions import UserError


class EsgMetricAskFeedback(models.TransientModel,):
    _name = "esg.metric.ask.feedback"
    _description = "Ask Stakeholders to Review CSRD Metrics"

    def _default_metric_ids(self):
        if self.env.context.get("active_model") == "esg.metric":
            return [(6, 0, self.env.context.get("active_ids") or [])]
        return [(6, 0, self.env.context.get("default_metric_ids") or [])]

    def _default_template_id(self):
        return self.env.ref("esg.esg_metric_survey_mail_template", raise_if_not_found=False)

    def _default_survey_template_id(self):
        return self.env.ref("esg.esg_metric_survey_template", raise_if_not_found=False)

    metric_ids = fields.Many2many(
        "esg.metric",
        string="Metrics",
        required=True,
        default=_default_metric_ids,
    )
    template_id = fields.Many2one(
        "mail.template", string="Email Template", default=lambda self: self._default_template_id()
    )
    author_id = fields.Many2one(
        "res.partner", string="Author", default=lambda self: self.env.user.partner_id
    )
    survey_template_id = fields.Many2one(
        "survey.survey",
        string="Survey Template",
        required=True,
        default=lambda self: self._default_survey_template_id(),
    )
    partner_ids = fields.Many2many(
        "res.partner", string="Stakeholders", required=True
    )
    deadline = fields.Date(
        string="Answer Deadline", required=True, default=fields.Date.context_today
    )

    def _check_access_rights(self):
        if not (
            self.env.user.has_group("esg.esg_group_manager")
            and self.env.user.has_group("survey.group_survey_user")
        ):
            raise UserError(
                self.env._(
                    "Stakeholder reviews require both ESG Administrator and Survey User access."
                )
            )

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        return records

    def action_send(self):
        self.ensure_one()
        self._check_access_rights()
        if not self.metric_ids:
            raise UserError(self.env._("Select at least one metric to review."))
        if not self.partner_ids:
            raise UserError(self.env._("Add at least one stakeholder to survey."))
        template = self.survey_template_id or self.env.ref(
            "esg.esg_metric_survey_template", raise_if_not_found=False
        )
        if not template:
            raise UserError(self.env._("No stakeholder survey template is configured."))
        survey = template.sudo().copy(
            {
                "title": template.sudo().title,
                "survey_type": "custom",
                "access_mode": "token",
                "users_login_required": False,
                "users_can_go_back": True,
                "is_attempts_limited": True,
                "attempts_limit": 1,
                "is_time_limited": False,
                "scoring_type": "no_scoring",
                "certification": False,
                "questions_layout": "one_page",
                "questions_selection": "all",
                "active": True,
                "user_id": self.env.user.id,
            }
        )
        sequence = 10
        Question = self.env["survey.question"]
        Link = self.env["esg.metric.to.survey.question"]
        for metric in (self.metric_ids):
            for score_type, label in (
                ("impact", self.env._("Impact severity")),
                ("financial", self.env._("Financial severity")),
            ):
                question = Question.sudo().create(
                    {
                        "survey_id": survey.id,
                        "title": f"{metric.name} - {label}",
                        "question_type": "scale",
                        "scale_min": 1,
                        "scale_max": 5,
                        "scale_min_label": self.env._("Very low"),
                        "scale_max_label": self.env._("Very high"),
                        "constr_mandatory": True,
                        "sequence": sequence,
                    }
                )
                sequence += 10
                Link.sudo().create(
                    {
                        "metric_id": metric.id,
                        "question_id": question.id,
                        "metric_score_type": score_type,
                    }
                )
        today = fields.Date.context_today(self)
        deadline_date = self.deadline or today
        deadline_dt = datetime.combine(deadline_date, time(23, 59, 59))
        mail_template = self.template_id or self._default_template_id()
        for partner in self.partner_ids:
            user_input = survey.with_context(bypass_attempts_limit=True)._create_answer(
                partner=partner,
                email=partner.email or False,
                check_attempts=False,
                deadline=deadline_dt,
            )
            if not user_input:
                continue
            if mail_template:
                mail_template.sudo().send_mail(
                    user_input.id, force_send=False, raise_exception=False
                )
            else:
                base_url = (
                    self.env["ir.config_parameter"]
                    .sudo()
                    .get_str("web.base.url", "")
                    .rstrip("/")
                )
                url = f"{base_url}{user_input.get_start_url()}"
                self.env["mail.mail"].sudo().create(
                    {
                        "subject": self.env._("Stakeholder review requested"),
                        "email_from": (self.author_id.email_formatted if self.author_id else False)
                        or self.env.user.email_formatted
                        or False,
                        "email_to": partner.email or user_input.email or False,
                        "recipient_ids": [Command.link(partner.id)],
                        "body_html": (
                            f"<p>{self.env._('Please review the sustainability metrics.')}</p>"
                            f"<p><a href='{url}'>{self.env._('Open the survey')}</a></p>"
                        ),
                        "model": "survey.user_input",
                        "res_id": user_input.id,
                    }
                )
        return {"type": "ir.actions.act_window_close"}
