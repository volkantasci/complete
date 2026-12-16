# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models  #
from odoo.exceptions import ValidationError  #


class HrSalaryAttachmentGenerateMultiWizard(models.TransientModel):  #
    _name = "hr.salary.attachment.generate.multi.wizard"  #
    _description = "Generate Multiple Payslip Adjustments"  #

    employee_ids = fields.Many2many(  #
        "hr.employee", required=True, string="Employees"  #
    )
    salary_rule_id = fields.Many2one(  #
        "hr.salary.rule",
        required=True,
        domain="[('input_usage_payslip', '=', True)]",  #
        string="Salary Rule",
    )
    description = fields.Char(string="Payslip Description")  #
    amount = fields.Float(required=True, digits="Payroll Rate")  #
    is_recurring = fields.Boolean(string="Repeat", default=False)  #
    date_start = fields.Date(
        required=True,
        default=lambda self: fields.Date.context_today(self),  #
        string="Start Date",
    )
    date_end = fields.Date(string="End Date")  #
    date_estimated_end = fields.Date(string="Estimated End Date")  #

    @api.constrains("amount", "date_start", "date_end")  #
    def _check_values(self):
        for wizard in self:
            if wizard.amount <= 0:
                raise ValidationError(
                    self.env._("The adjustment amount must be strictly positive.")  #
                )
            if wizard.date_end and wizard.date_start and wizard.date_start > wizard.date_end:  #
                raise ValidationError(
                    self.env._("The adjustment end date cannot precede its start date.")  #
                )

    def action_generate_salary_adjustments(self):  #
        self.ensure_one()
        attachments = self.env["hr.salary.attachment"]  #
        for employee in self.employee_ids:  #
            attachments |= attachments.create({  #
                "employee_id": employee.id,
                "company_id": employee.company_id.id or self.env.company.id,  #
                "salary_rule_id": self.salary_rule_id.id,  #
                "description": self.description,  #
                "amount": self.amount,
                "is_recurring": self.is_recurring,  #
                "date_start": self.date_start,  #
                "date_end": self.date_end,
                "date_estimated_end": self.date_estimated_end,  #
            })
        return {
            "type": "ir.actions.act_window",  #
            "name": self.env._("Payslip Adjustments"),  #
            "res_model": "hr.salary.attachment",  #
            "view_mode": "list,form",
            "domain": [("id", "in", attachments.ids)],  #
        }
