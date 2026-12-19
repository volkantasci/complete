# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class HrReferralSendSms(
    models.TransientModel,
):
    _name = "hr.referral.send.sms"
    _description = "Send Referral by SMS"

    job_id = fields.Many2one("hr.job", string="Job Position")
    url = fields.Char(string="Referral Link")
    recipient = fields.Char(required=True, string="Recipient")
    body_plaintext = fields.Text(string="Message")

    def _render_body(self, job, url):
        return str(
            self.env["ir.qweb"]._render(
                "hr_referral.referral_campaign_sms_template",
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
                values["url"] = job.get_referral_link("sms")
            if not values.get("body_plaintext"):
                record = self.new({"job_id": job.id if job else False})
                values["body_plaintext"] = record._render_body(
                    job, values.get("url") or ""
                )
            prepared.append(values)
        return super().create(prepared)

    @api.onchange("job_id")
    def _onchange_job_id(self):
        for wizard in self:
            if wizard.job_id and not wizard.body_plaintext:
                if not wizard.url:
                    wizard.url = wizard.job_id.get_referral_link("sms")
                wizard.body_plaintext = wizard._render_body(
                    wizard.job_id, wizard.url
                )

    def send_sms_referral(self):
        self.ensure_one()
        if not self.recipient:
            return {"type": "ir.actions.act_window_close"}
        self.env["sms.sms"].sudo().create(
            {
                "number": self.recipient,
                "body": self.body_plaintext
                or self._render_body(self.job_id, self.url or ""),
            }
        )
        return {"type": "ir.actions.act_window_close"}
