# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models
from odoo.exceptions import ValidationError


class HrReferralAlertMailWizard(
    models.TransientModel,
):
    _name = "hr.referral.alert.mail.wizard"
    _description = "Send Referral Alert by Email"

    user_ids = fields.Many2many("res.users", string="Recipients")
    subject = fields.Char(string="Subject")
    body = fields.Html(string="Body")

    def send_mail_referral_alert(self):
        self.ensure_one()
        if not self.user_ids:
            raise ValidationError(
                self.env._("Select at least one recipient before sending the alert.")
            )
        subject = self.subject or self.env._("Referral program update")
        body = self.body or str(
            self.env["ir.qweb"]._render(
                "hr_referral.referral_email_body_template",
                {
                    "job": self.env["hr.job"],
                    "job_name": "",
                    "job_url": "",
                    "url": "",
                    "employee": self.env.user,
                    "employee_name": self.env.user.name or "",
                },
                raise_if_not_found=False,
            )
            or ""
        )
        values = []
        for user in self.user_ids:
            email = user.email or (user.partner_id.email if user.partner_id else "")
            if not email:
                continue
            values.append(
                {
                    "subject": subject,
                    "body_html": body,
                    "email_to": email,
                    "email_from": self.env.user.email_formatted
                    or self.env.user.email
                    or self.env.company.email
                    or "",
                    "auto_delete": False,
                }
            )
        if values:
            self.env["mail.mail"].sudo().create(values)
        return {"type": "ir.actions.act_window_close"}
