# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import secrets

from odoo import api, fields, models
from odoo.exceptions import UserError


class HrApplicant(models.Model):
    _inherit = "hr.applicant"

    interview_invite_code = fields.Char(
        string="Interview Invite Code",
        copy=False,
        index=True,
        readonly=True,
    )
    interview_type_id = fields.Many2one(
        "appointment.type",
        string="Interview Appointment Type",
        ondelete="set null",
        copy=False,
    )
    interview_invite_id = fields.Many2one(
        "appointment.invite",
        string="Interview Invite Link",
        readonly=True,
        copy=False,
        ondelete="set null",
    )
    interview_invite_url = fields.Char(
        string="Interview Scheduling URL",
        compute="_compute_interview_invite_url",
    )

    @api.model_create_multi
    def create(self, vals_list):
        applicants = super().create(vals_list)
        applicants._ensure_interview_code()
        return applicants

    def _ensure_interview_code(self):
        for applicant in self:
            if not applicant.interview_invite_code:
                applicant.sudo().interview_invite_code = secrets.token_urlsafe(16)
        return self

    @api.depends("interview_invite_code")
    def _compute_interview_invite_url(self):
        for applicant in self:
            code = applicant.interview_invite_code
            base_url = (applicant.get_base_url() or "").rstrip("/")
            applicant.interview_invite_url = (
                f"{base_url}/appointment/interview/{code}" if code else False
            )

    def _interview_invite_type(self):
        self.ensure_one()
        if not self.interview_type_id:
            user = self.recruiter_id.user_id or self.env.user
            self.sudo().interview_type_id = (
                self.env["appointment.type"].sudo()._hr_recruitment_interviewer_type(user)
            )
        return self.interview_type_id

    def _ensure_interview_invite(self):
        self.ensure_one()
        self._ensure_interview_code()
        invite = self.interview_invite_id
        if invite and invite.exists():
            return invite
        app_type = self._interview_invite_type()
        short_code = f"int-{self.id}-{self.interview_invite_code[:10]}"
        invite = (
            self.env["appointment.invite"]
            .sudo()
            .create(
                {
                    "access_token": self.interview_invite_code,
                    "short_code": short_code,
                    "appointment_type_ids": [(6, 0, [app_type.id])],
                    "applicant_id": self.id,
                }
            )
        )
        self.sudo().interview_invite_id = invite.id
        return invite

    def action_schedule_interview(self):
        """Send the applicant a private self-service interview scheduling link."""
        template = self.env.ref(
            "appointment_hr_recruitment.applicant_interview_schedule_mail_template",
            raise_if_not_found=False,
        )
        for applicant in self:
            if not applicant.email_from:
                raise UserError(
                    self.env._(
                        "The applicant must have an email address to receive a scheduling link."
                    )
                )
            applicant._ensure_interview_invite()
            if template:
                applicant.message_post_with_source(
                    template,
                    subtype_xmlid="mail.mt_note",
                )
            else:
                applicant.message_post(
                    body=self.env._("Schedule the interview at %s", applicant.interview_invite_url),
                    subtype_xmlid="mail.mt_note",
                )
        return True

    def action_create_meeting(self):
        res = super().action_create_meeting()
        applicant = self[:1]
        if applicant:
            app_type = applicant._interview_invite_type()
            res["context"] = dict(res.get("context") or {})
            res["context"]["default_appointment_type_id"] = app_type.id
            res["context"]["default_applicant_id"] = applicant.id
        return res
