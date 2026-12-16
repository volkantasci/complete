# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo import fields as odoo_fields  # doc-pay
from odoo import models as odoo_models  # doc-pay
from odoo.exceptions import UserError  # doc-pay


class PayslipMailTransient(odoo_models.TransientModel):  # doc-pay
    _name = "hr.payslip.send.mail"  # doc-pay
    _description = "Send Payslips By Email"  # doc-pay

    employee_id = odoo_fields.Many2one(  # doc-pay
        "hr.employee",
        string='Employee',
        readonly=True,
    )
    payslip_ids = odoo_fields.Many2many(  # doc-pay
        "hr.payslip",
        string='Payslips',
        required=True,
    )
    custom_comment = odoo_fields.Text(  # doc-pay
        string='Custom Comment',
    )
    notify = odoo_fields.Boolean(  # doc-pay
        string='Notify Employees',
        default=True,
    )

    def default_get(self, fields_list):  # doc-pay
        defaults = super().default_get(fields_list)  # doc-pay
        context = self.env.context
        if context.get("active_model") == "hr.payslip":  # doc-pay
            active_ids = context.get("active_ids") or (  # doc-pay
                [context["active_id"]]
                if context.get("active_id")
                else []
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
                        Command.link(slip.id) for slip in payslips  # doc-pay
                    ]
        return defaults

    def action_send(self):
        self.ensure_one()
        if not self.payslip_ids:
            raise UserError(
                self.env._(
                    'Select at least one payslip to send by email.'  # doc-pay
                )
            )
        missing = self.payslip_ids.filtered(  # doc-pay
            lambda slip: not slip.employee_id.sudo().work_email  # doc-pay
        )
        if missing:
            raise UserError(
                self.env._(
                    'Some employees have no work email configured.',  # doc-pay
                )
            )
        template = self.env.ref(
            "hr_payroll.email_template_new_payslip",  # doc-pay
            raise_if_not_found=False,
        )
        for slip in self.payslip_ids:  # doc-pay
            if template:
                slip.sudo().message_post_with_template(template.id)  # doc-pay
            else:
                slip.sudo().message_post(
                    body=self.custom_comment or ""  # doc-pay
                )
        return {"type": "ir.actions.act_window_close"}  # doc-pay
