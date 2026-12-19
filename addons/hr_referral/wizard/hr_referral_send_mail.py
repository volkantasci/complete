# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class HrReferralSendMail(
    models.TransientModel,
):
    _name = "hr.referral.send.mail"
    _description = "Send Referral by Email"

    job_id = fields.Many2one("hr.job", string="Job Position")
    url = fields.Char(string="Referral Link")
    email_to = fields.Char(string="Recipient", required=True)
    subject = fields.Char(string="Subject")
    body_html = fields.Html(string="Body")

    def _render_body(self, job, url):
        return str(
            self.env["ir.qweb"]._render(
                "hr_referral.referral_email_body_template",
                {
                    "job": job,
                    "job_name": job.name if job else "",
                    "job_url": url or "",
                    "url": url or "",
                    "employee": self.env.user,
                    "employee_name": self.env.user.name or "",
                },
                raise_if_not_found=False,
            )
            or ""
        )

    def _default_subject(self, job):
        if job:
            return self.env._("A role worth a look: %(job)s", job=job.name)
        return self.env._("A role worth a look")

    @api.model_create_multi
    def create(self, vals_list):
        prepared = []
        for vals in vals_list:
            values = dict(vals)
            job = (
                self.env["hr.job"].browse(values["job_id"])
                if values.get("job_id")
                else self.env["hr.job"]
            )
            if job and not values.get("url"):
                values["url"] = job.get_referral_link("email")
            if not values.get("subject"):
                values["subject"] = self._default_subject(job)
            if not values.get("body_html"):
                record = self.new({"job_id": job.id if job else False})
                values["body_html"] = record._render_body(
                    job, values.get("url") or ""
                )
            prepared.append(values)
        return super().create(prepared)

    @api.onchange("job_id")
    def _onchange_job_id(self):
        for wizard in self:
            if wizard.job_id:
                if not wizard.url:
                    wizard.url = wizard.job_id.get_referral_link("email")
                if not wizard.subject:
                    wizard.subject = wizard._default_subject(wizard.job_id)
                if not wizard.body_html:
                    wizard.body_html = wizard._render_body(
                        wizard.job_id, wizard.url
                    )

    def send_mail_referral(self):
        self.ensure_one()
        job = self.job_id
        url = self.url or (job.get_referral_link("email") if job else "")
        subject = self.subject or self._default_subject(job)
        body = self.body_html or self._render_body(job, url)
        self.env["mail.mail"].sudo().create(
            {
                "subject": subject,
                "body_html": body,
                "email_to": self.email_to,
                "email_from": self.env.user.email_formatted
                or self.env.user.email
                or self.env.company.email
                or "",
                "auto_delete": False,
            }
        )
        return {"type": "ir.actions.act_window_close"}
