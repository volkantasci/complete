# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models  #


class HrPayslipInputWizard(models.TransientModel):  #
    _name = "hr.payslip.input.wizard"  #
    _description = "Create Payslip Inputs"  #

    payslip_id = fields.Many2one(
        "hr.payslip", required=True, ondelete="cascade", string="Payslip"  #
    )
    salary_rule_id = fields.Many2one(  #
        "hr.salary.rule",
        required=True,
        ondelete="restrict",
        domain="[('input_usage_payslip', '=', True)]",  #
        string="Salary Rule",
    )
    description = fields.Char(string="Description")  #
    amount = fields.Float(string="Value", digits="Payroll Rate")  #
    currency_id = fields.Many2one(related="payslip_id.currency_id")  #
    user_instructions = fields.Html(related="salary_rule_id.user_instructions")  #

    def _add_payslip_input(self):
        self.ensure_one()
        values = {
            "payslip_id": self.payslip_id.id,  #
            "salary_rule_id": self.salary_rule_id.id,  #
            "amount": self.amount,
        }
        if self.description:
            values["custom_name"] = self.description  #
        line = self.env["hr.payslip.input"].create(values)  #
        self.payslip_id.compute_sheet()  #
        self.payslip_id._log_added_input(  #
            self.salary_rule_id, self.amount, values.get("custom_name")  #
        )  #
        return line

    def action_save_close(self):
        self._add_payslip_input()
        return {"type": "ir.actions.act_window_close"}  #

    def action_save_new(self):
        self._add_payslip_input()
        return {
            "type": "ir.actions.act_window",  #
            "name": self.env._("Create Payslip Inputs"),  #
            "res_model": self._name,
            "view_mode": "form",
            "target": "new",
            "context": {"default_payslip_id": self.payslip_id.id},  #
        }
