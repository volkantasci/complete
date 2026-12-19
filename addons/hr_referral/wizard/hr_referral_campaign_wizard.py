# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class HrReferralCampaignWizard(
    models.TransientModel,
):
    _name = "hr.referral.campaign.wizard"
    _description = "Referral Promotion Campaign"

    job_id = fields.Many2one("hr.job", string="Job Position", required=True)
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
    )
    recipient = fields.Selection(
        selection=[
            ("all_users", "All Employee Users"),
            ("specific_users", "Selected Employees"),
            ("specific_departments", "Selected Departments"),
        ],
        string="Recipients",
        default="all_users",
        required=True,
    )
    employee_ids = fields.Many2many("hr.employee", string="Employees")
    department_ids = fields.Many2many("hr.department", string="Departments")
    send_by = fields.Selection(
        selection=[("mail", "Email"), ("sms", "SMS")],
        string="Send By",
        default="mail",
        required=True,
    )
    subject = fields.Char(string="Subject")
    body_html = fields.Html(string="Email Body")
    body_sms = fields.Text(string="SMS Body")

    def _render_template(self, xmlid, job, url):
        return str(
            self.env["ir.qweb"]._render(
                xmlid,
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

    def _default_subject(self):
        self.ensure_one()
        if self.job_id:
            return self.env._(
                "Referral opportunity: %(job)s", job=self.job_id.name
            )
        return self.env._("Referral opportunity")

    def _default_body_html(self):
        self.ensure_one()
        url = self.job_id.website_url if self.job_id else ""
        return self._render_template(
            "hr_referral.referral_campaign_email_body_template",
            self.job_id,
            url,
        )

    def _default_body_sms(self):
        self.ensure_one()
        url = self.job_id.website_url if self.job_id else ""
        return self._render_template(
            "hr_referral.referral_campaign_sms_template", self.job_id, url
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
            if job and not values.get("company_id") and job.company_id:
                values["company_id"] = job.company_id.id
            if not values.get("subject"):
                record = self.new(values)
                values["subject"] = record._default_subject()
            if not values.get("body_html"):
                record = self.new(values)
                values["body_html"] = record._default_body_html()
            if not values.get("body_sms"):
                record = self.new(values)
                values["body_sms"] = record._default_body_sms()
            prepared.append(values)
        records = super(HrReferralCampaignWizard, self.sudo()).create(prepared)
        return records.with_env(self.env)

    def write(self, vals):
        if set(vals) <= {"employee_ids", "department_ids"} and not self.env.user.has_group(
            "hr.group_hr_user"
        ):
            return super(HrReferralCampaignWizard, self.sudo()).write(vals)
        return super().write(vals)

    @api.onchange("job_id", "send_by")
    def _onchange_job_id(self):
        for wizard in self:
            if not wizard.job_id:
                continue
            if not wizard.subject:
                wizard.subject = wizard._default_subject()
            if not wizard.body_html:
                wizard.body_html = wizard._default_body_html()
            if not wizard.body_sms:
                wizard.body_sms = wizard._default_body_sms()

    def _get_target_employees(self):
        self.ensure_one()
        Employee = self.env["hr.employee"].sudo()
        if self.recipient == "specific_users":
            return self.sudo().employee_ids
        if self.recipient == "specific_departments":
            return Employee.search(
                [
                    ("department_id", "in", self.department_ids.ids),
                    ("company_id", "in", [self.company_id.id, False]),
                ]
            )
        return Employee.search(
            [
                ("user_id", "!=", False),
                ("user_id.share", "=", False),
                ("company_id", "in", [self.company_id.id, False]),
            ]
        )

    def _get_target_users(self):
        self.ensure_one()
        if self.recipient == "all_users":
            return self.env["res.users"].sudo().search(
                [
                    ("share", "=", False),
                    ("active", "=", True),
                    ("company_ids", "in", [self.company_id.id]),
                ]
            )
        employees = self._get_target_employees()
        return employees.mapped("user_id").filtered("id")

    def _contact_for_user(self, user):
        employee = (
            self.env["hr.employee"]
            .sudo()
            .search([("user_id", "=", user.id)], limit=1)
        )
        if employee:
            name = employee.name or user.name or ""
            email = employee.work_email or user.email or ""
            phone = (
                employee.work_phone
                or employee.mobile_phone
                or user.phone
                or ""
            )
        else:
            name = user.name or ""
            email = user.email or ""
            phone = user.phone or ""
        return name, email, phone

    def _replace_placeholders(self, text, name, url):
        if not text:
            return text
        return (
            str(text)
            .replace("[employee_name]", name or "")
            .replace("[job_url]", url or "")
            .replace("[job_name]", self.job_id.name or "")
        )

    def action_send_referral_campaign(self):
        self.ensure_one()
        published = self.job_id.website_published or self.job_id.is_published
        if not published:
            raise ValidationError(
                self.env._(
                    "The job position must be published before a referral "
                    "campaign can be launched."
                )
            )
        users = self._get_target_users()
        if not users:
            raise ValidationError(
                self.env._("Select at least one employee to send the campaign to.")
            )
        channel = "email" if self.send_by == "mail" else "sms"
        subject = self.subject or self._default_subject()
        body_html = self.body_html or self._default_body_html()
        body_sms = self.body_sms or self._default_body_sms()
        skipped = []
        sent_count = 0
        mail_values = []
        sms_values = []
        for user in users:
            name, email, phone = self._contact_for_user(user)
            tracker = self.job_id.search_or_create_referral_links(
                users=user, channel=channel
            )
            url = tracker[:1].short_url if tracker else ""
            if self.send_by == "mail":
                if not email:
                    skipped.append(name or user.name or "")
                    continue
                mail_values.append(
                    {
                        "subject": self._replace_placeholders(subject, name, url),
                        "body_html": self._replace_placeholders(
                            body_html, name, url
                        ),
                        "email_to": email,
                        "email_from": self.env.user.email_formatted
                        or self.env.user.email
                        or self.company_id.email
                        or "",
                        "auto_delete": False,
                    }
                )
            else:
                if not phone:
                    skipped.append(name or user.name or "")
                    continue
                sms_values.append(
                    {
                        "number": phone,
                        "body": self._replace_placeholders(body_sms, name, url),
                    }
                )
            sent_count += 1
        if mail_values:
            self.env["mail.mail"].sudo().create(mail_values)
        if sms_values:
            self.env["sms.sms"].sudo().create(sms_values)
        if skipped:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": self.env._("Referral campaign"),
                    "message": self.env._(
                        "Sent %(sent)s message(s). Skipped recipients without "
                        "a usable contact: %(skipped)s",
                        sent=sent_count,
                        skipped=", ".join(skipped),
                    ),
                    "sticky": False,
                    "type": "warning",
                },
            }
        return {"type": "ir.actions.act_window_close"}
