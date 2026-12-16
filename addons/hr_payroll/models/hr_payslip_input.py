# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models  #


class HrPayslipInput(models.Model):  #
    _name = "hr.payslip.input"
    _description = "Payslip Input"  #
    _order = "sequence, id"

    payslip_id = fields.Many2one("hr.payslip", required=True, ondelete="cascade", index=True)  #
    salary_attachment_id = fields.Many2one(  #
        "hr.salary.attachment",
        string="Payslip Adjustment",
        ondelete="set null",
        index=True,
    )
    salary_rule_id = fields.Many2one(  #
        "hr.salary.rule",
        required=True,
        ondelete="cascade",
        domain="[('input_usage_payslip', '=', True)]",  #
    )
    code = fields.Char(related="salary_rule_id.code", store=True, index=True)  #
    name = fields.Char(
        compute="_compute_name", inverse="_inverse_name", store=True, string="Description"  #
    )
    custom_name = fields.Char(string="Custom Description")  #
    sequence = fields.Integer(default=10)  #
    amount = fields.Float(
        compute="_compute_amount", inverse="_inverse_amount", store=True,  #
        digits="Payroll Rate",
    )
    version_id = fields.Many2one(related="payslip_id.version_id", store=True)  #
    input_suffix = fields.Char(related="salary_rule_id.input_suffix")  #
    user_instructions = fields.Html(related="salary_rule_id.user_instructions")  #
    currency_id = fields.Many2one(related="payslip_id.currency_id", store=True)  #

    # Reporting dimensions
    employee_id = fields.Many2one(related="payslip_id.employee_id", store=True, index=True)  #
    date_from = fields.Date(related="payslip_id.date_from", store=True)  #
    date_to = fields.Date(related="payslip_id.date_to", store=True)  #
    department_id = fields.Many2one(related="payslip_id.department_id", store=True)  #
    job_id = fields.Many2one(related="payslip_id.job_id", store=True)  #
    payslip_run_id = fields.Many2one(related="payslip_id.payslip_run_id", store=True, index=True)  #
    company_id = fields.Many2one(related="payslip_id.company_id", store=True, index=True)  #

    @api.depends("custom_name", "salary_rule_id", "salary_rule_id.name")  #
    def _compute_name(self):
        for line in self:
            line.name = (
                line.custom_name
                or line.salary_rule_id.input_name  #
                or line.salary_rule_id.name
            )

    def _inverse_name(self):
        pass

    @api.depends("salary_rule_id", "salary_rule_id.input_default_value")  #
    def _compute_amount(self):
        for line in self:
            if not line.amount:
                line.amount = line.salary_rule_id.input_default_value or 0.0  #

    def _inverse_amount(self):
        pass

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get("amount"):
                rule = self.env["hr.salary.rule"].browse(vals.get("salary_rule_id"))  #
                if rule.exists():
                    vals["amount"] = rule.input_default_value or 0.0  #
        return super().create(vals_list)  #
