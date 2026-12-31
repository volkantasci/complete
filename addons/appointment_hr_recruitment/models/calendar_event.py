# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class CalendarEvent(models.Model):
    _inherit = "calendar.event"

    interview_invite_applicant_id = fields.Many2one(
        "hr.applicant",
        string="Interview Applicant",
        readonly=True,
        copy=False,
        ondelete="set null",
        index="btree_not_null",
    )

    @api.model_create_multi
    def create(self, vals_list):
        events = super().create(vals_list)
        events._hr_recruitment_link_interview()
        return events

    def _hr_recruitment_link_interview(self):
        for event in self:
            applicant = event.interview_invite_applicant_id
            if not applicant:
                invite = event.appointment_invite_id
                if invite and invite.applicant_id:
                    applicant = invite.applicant_id
                    event.sudo().interview_invite_applicant_id = applicant.id
            if not applicant:
                continue
            vals = {}
            if not event.applicant_id:
                vals["applicant_id"] = applicant.id
            if not event.name:
                vals["name"] = applicant.partner_name or applicant.display_name
            if vals:
                event.sudo().write(vals)
            participants = {
                p.id
                for p in (applicant.partner_id | event.user_id.partner_id).filtered(
                    lambda partner: partner.id
                )
            }
            if participants:
                event.sudo().write({"partner_ids": [(4, pid) for pid in participants]})
            applicant.sudo().message_post(
                body=self.env._("Interview scheduled: %s", event.name or ""),
                subtype_xmlid="mail.mt_note",
            )
