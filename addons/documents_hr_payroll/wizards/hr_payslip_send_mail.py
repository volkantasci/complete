# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo import fields as odoo_fields
from odoo import models as odoo_models
from odoo.exceptions import UserError


class PayslipMailTransient(odoo_models.TransientModel):
    _name = "hr.payslip.send.mail"
    _description = "Send Payslips By Email"

    employee_id = odoo_fields.Many2one(
        "hr.employee",
        string='Employee',
        readonly=True,
    )
    payslip_ids = odoo_fields.Many2many(
        "hr.payslip",
        string='Payslips',
        required=True,
    )
    custom_comment = odoo_fields.Text(
        string='Custom Comment',
    )
    notify = odoo_fields.Boolean(
        string='Notify Employees',
        default=True,
    )

    def default_get(self, fields_list):
        defaults = super().default_get(fields_list)
        context = self.env.context
        if context.get("active_model") == "hr.payslip":
            active_ids = context.get("active_ids") or (
                [context["active_id"]]
                if context.get("active_id")
                else []
            )
            if active_ids and "payslip_ids" not in defaults:
                defaults["payslip_ids"] = [
                    Command.link(payslip_id)
                    for payslip_id in active_ids
                ]
        if context.get("active_model") == "hr.employee":
            employee = (
                self.env["hr.employee"]
                .browse(context.get("active_id"))
                .exists()
            )
            if employee:
                defaults["employee_id"] = employee.id
                payslips = (
                    self.env["hr.payslip"]
                    .sudo()
                    .search(
                        [
                            ("employee_id", "=", employee.id),
                            ("state", "in", ("validated", "paid")),
                        ]
                    )
                )
                if "payslip_ids" not in defaults:
                    defaults["payslip_ids"] = [
                        Command.link(slip.id) for slip in payslips
                    ]
        return defaults

    def action_send(self):
        self.ensure_one()
        if not self.payslip_ids:
            raise UserError(
                self.env._(
                    'Select at least one payslip to send by email.'
                )
            )
        missing = self.payslip_ids.filtered(
            lambda slip: not slip.employee_id.sudo().work_email
        )
        if missing:
            raise UserError(
                self.env._(
                    'Some employees have no work email configured.',
                )
            )
        template = self.env.ref(
            "hr_payroll.email_template_new_payslip",
            raise_if_not_found=False,
        )
        for slip in self.payslip_ids:
            if template:
                slip.sudo().message_post_with_template(template.id)
            else:
                slip.sudo().message_post(
                    body=self.custom_comment or ""
                )
        return {"type": "ir.actions.act_window_close"}
