# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from markupsafe import Markup
from odoo import Command
from odoo import fields as odoo_fields  # doc-pay
from odoo import models as odoo_models  # doc-pay
from odoo.exceptions import UserError  # doc-pay


class PayslipMailTransient(odoo_models.TransientModel):  # doc-pay
    _name = "hr.payslip.send.mail"  # doc-pay
    _description = "Send Payslips By Email"  # doc-pay

    employee_id = odoo_fields.Many2one(  # doc-pay
        "hr.employee",
        string="Employee",
        readonly=True,
    )
    payslip_ids = odoo_fields.Many2many(  # doc-pay
        "hr.payslip",
        string="Payslips",
        required=True,
    )
    custom_comment = odoo_fields.Text(  # doc-pay
        string="Custom Comment",
    )
    notify = odoo_fields.Boolean(  # doc-pay
        string="Notify Employees",
        default=True,
    )

    def default_get(self, fields_list):  # doc-pay
        defaults = super().default_get(fields_list)  # doc-pay
        context = self.env.context
        if context.get("active_model") == "hr.payslip":  # doc-pay
            active_ids = context.get("active_ids") or (  # doc-pay
                [context["active_id"]] if context.get("active_id") else []
            )
            if active_ids and "payslip_ids" not in defaults:  # doc-pay
                defaults["payslip_ids"] = [
                    Command.link(payslip_id)
                    for payslip_id in active_ids  # doc-pay
                ]
        if context.get("active_model") == "hr.employee":  # doc-pay
            employee = (
                self.env["hr.employee"]
                .browse(context.get("active_id"))  # doc-pay
                .exists()
            )
            if employee:
                defaults["employee_id"] = employee.id  # doc-pay
                payslips = (
                    self.env["hr.payslip"]
                    .sudo()
                    .search(
                        [
                            ("employee_id", "=", employee.id),  # doc-pay
                            ("state", "in", ("validated", "paid")),  # doc-pay
                        ]
                    )
                )
                if "payslip_ids" not in defaults:  # doc-pay
                    defaults["payslip_ids"] = [
                        Command.link(slip.id)
                        for slip in payslips  # doc-pay
                    ]
        return defaults

    def _env_for_lang(self, lang):  # doc-pay
        if lang:
            return self.env(context=dict(self.env.context, lang=lang))
        return self.env

    def _get_employee_email(self, employee):  # doc-pay
        """Return the employee's private email, then the work email when unset."""
        emp = employee.sudo()
        return (emp.private_email or emp.work_email or "").strip()

    def _get_employee_lang(self, employee):  # doc-pay
        """Employee language, falling back to the work-contact/partner language."""
        emp = employee.sudo()
        return emp.lang or (emp.work_contact_id.lang if emp.work_contact_id else False) or False

    def _get_payslips_by_employee(self):  # doc-pay
        by_employee = {}
        for slip in self.sudo().payslip_ids:
            employee = slip.employee_id.sudo()
            by_employee.setdefault(employee.id, employee)
        return by_employee

    def _render_payslip_body(self, employee, payslips, lang):  # doc-pay
        env = self._env_for_lang(lang)
        lines = [
            Markup("<p>%s</p>") % env._("Hello,"),
            Markup("<p>%s</p>") % env._("Your payslips are available in your employee documents:"),
            Markup("<ul>"),
        ]
        for slip in payslips:
            link = slip.document_access_url
            if not link:
                continue
            url = f"{slip.get_base_url()}{link}"
            lines.append(
                Markup('<li><a href="%s">%s</a></li>') % (url, slip.name or slip.display_name)
            )
        lines.append(Markup("</ul>"))
        if self.custom_comment:
            lines.append(Markup("<p>%s</p>") % self.custom_comment)
        return Markup("").join(lines)

    def _get_mail_values(self, employee, payslips, lang, email):  # doc-pay
        env = self._env_for_lang(lang)
        body = self._render_payslip_body(employee, payslips, lang)
        company = employee.company_id.sudo() or self.env.company
        body_html = env["mail.render.mixin"]._render_encapsulate(
            "mail.mail_notification_light",
            body,
            add_context={
                "company": company,
                "record_name": employee.name,
                "model_description": env._("Payslip"),
            },
            context_record=payslips[:1],
        )
        return {
            "subject": env._("Your payslips - %(company)s", company=company.name),
            "body_html": body_html,
            "email_to": email,
            "email_from": self.env.user.email_formatted or company.email_formatted or "",
            "auto_delete": True,
        }

    def action_send(self):
        self.ensure_one()
        if not (self.env.su or self.env.user.has_group("hr_payroll.group_hr_payroll_user")):
            raise UserError(self.env._("You must be a Payroll User to send payslips."))
        if not self.payslip_ids:
            raise UserError(
                self.env._(
                    "Select at least one payslip to send by email."  # doc-pay
                )
            )
        Employee = self.env["hr.employee"].sudo()
        missing = Employee
        email_by_employee = {}
        for employee in self._get_payslips_by_employee().values():
            email = self._get_employee_email(employee)
            if not email:
                missing |= employee
            else:
                email_by_employee[employee.id] = email
        if missing:
            names = ", ".join(missing.mapped("display_name"))
            raise UserError(
                self.env._(
                    "These employees have no private or work email: %(names)s",
                    names=names,
                )
            )
        slips_by_employee = {}
        for slip in self.sudo().payslip_ids:
            slips_by_employee.setdefault(slip.employee_id.id, self.env["hr.payslip"])
            slips_by_employee[slip.employee_id.id] |= slip
        Mail = self.env["mail.mail"].sudo()
        for emp_id, employee in self._get_payslips_by_employee().items():
            payslips = slips_by_employee.get(emp_id, self.env["hr.payslip"])
            lang = self._get_employee_lang(employee)
            mail_values = self._get_mail_values(employee, payslips, lang, email_by_employee[emp_id])
            Mail.create(mail_values)
        for slip in self.sudo().payslip_ids:
            slip.message_post(body=self.env._("Payslip sent to the employee by email."))
        return {"type": "ir.actions.act_window_close"}  # doc-pay
