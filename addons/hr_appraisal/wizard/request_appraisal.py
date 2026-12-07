# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from markupsafe import Markup
from odoo import Command, api, fields, models
from odoo.exceptions import AccessError


class CompleteAppraisalMailWizard(models.TransientModel):
    _name = "request.appraisal"
    _description = "Send Appraisal Email"
    _inherit = ["mail.composer.mixin"]

    appraisal_id = fields.Many2one("hr.appraisal", "Appraisal", required=True)
    employee_id = fields.Many2one(
        "hr.employee", "Employee", related="appraisal_id.employee_id"
    )
    author_id = fields.Many2one(
        "res.partner", "Author", default=lambda self: self.env.user.partner_id
    )
    recipient_ids = fields.Many2many(
        "res.partner",
        "request_appraisal_recipient_rel",
        "wizard_id",
        "partner_id",
        string="Recipients",
        required=True,
        compute="_init_mail_recipients",
        store=True,
        readonly=False,
    )
    user_body = fields.Html("Optional comment")

    def _expected_template_xmlid(self) -> str:
        self.ensure_one()
        if self.appraisal_id._is_self_appraisal():
            return "hr_appraisal.mail_template_appraisal_employee_request"
        return "hr_appraisal.mail_template_appraisal_reminder"

    def _compute_render_model(self) -> None:
        self.render_model = "hr.appraisal"

    @api.depends("appraisal_id")
    def _compute_template_id(self) -> None:
        for wiz in self:
            if wiz.appraisal_id:
                wiz.template_id = self.env.ref(
                    wiz._expected_template_xmlid(), raise_if_not_found=False
                )
            else:
                wiz.template_id = False

    @api.depends("appraisal_id", "template_id")
    def _compute_subject(self) -> None:
        for wiz in self:
            if wiz.template_id and wiz.appraisal_id:
                rendered = wiz.template_id.sudo()._render_field(
                    "subject", [wiz.appraisal_id.id], compute_lang=True
                )
                wiz.subject = rendered.get(wiz.appraisal_id.id) or self.env._("Appraisal Reminder")
            else:
                wiz.subject = self.env._("Appraisal Reminder")

    @api.depends("appraisal_id", "template_id")
    def _compute_body(self) -> None:
        for wiz in self:
            if wiz.template_id and wiz.appraisal_id:
                rendered = wiz.template_id.sudo()._render_field(
                    "body_html", [wiz.appraisal_id.id], compute_lang=True
                )
                wiz.body = rendered.get(wiz.appraisal_id.id) or ""
            else:
                wiz.body = ""

    @api.depends("appraisal_id")
    def _init_mail_recipients(self) -> None:
        is_officer = self.env.user.has_group("hr_appraisal.group_hr_appraisal_user")
        uid = self.env.uid
        for wiz in self:
            app = wiz.appraisal_id.sudo()
            if not app:
                wiz.recipient_ids = [Command.clear()]
                continue
            partners = self.env["res.partner"]
            if app.employee_id.user_id.id == uid:
                for mgr in app.manager_ids:
                    p = mgr.user_id.partner_id or mgr.work_contact_id
                    if p:
                        partners |= p
            else:
                emp_p = app.employee_id.user_id.partner_id or app.employee_id.work_contact_id
                if emp_p:
                    partners |= emp_p
                if is_officer and uid not in app.manager_ids.mapped("user_id").ids:
                    for mgr in app.manager_ids:
                        p = mgr.user_id.partner_id or mgr.work_contact_id
                        if p:
                            partners |= p
            wiz.recipient_ids = [Command.set(partners.ids)]

    def action_invite(self) -> dict:
        self.ensure_one()
        expected = self.env.ref(self._expected_template_xmlid(), raise_if_not_found=False)
        if not self.env.su and expected and self.template_id and self.template_id != expected:
            raise AccessError(self.env._("Unexpected appraisal email template selected."))
        tpl = expected or self.template_id
        body_html = ""
        if tpl:
            body_html = (
                tpl.sudo()._render_field(
                    "body_html", [self.appraisal_id.id], compute_lang=True
                ).get(self.appraisal_id.id)
                or ""
            )
        extra = (
            Markup("<div class='mb-2'>%s</div>") % Markup(self.user_body)
            if self.user_body
            else Markup("")
        )
        full_body = extra + Markup(body_html)
        self.appraisal_id.message_post(
            subject=self.subject or self.env._("Appraisal Reminder"),
            body=full_body,
            author_id=self.author_id.id if self.author_id else False,
            partner_ids=self.recipient_ids.ids,
            subtype_xmlid="mail.mt_comment",
            email_layout_xmlid="mail.mail_notification_light",
        )
        return {"type": "ir.actions.act_window_close"}
