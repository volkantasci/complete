# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ProductTemplateSalaryRule(models.Model):
    _inherit = "product.template"

    salary_rule_ids = fields.Many2many(
        comodel_name="hr.salary.rule",
        relation="product_template_hr_salary_rule_rel",
        column1="product_tmpl_id",
        column2="salary_rule_id",
        string="Payroll Salary Rules",
        domain="[('input_usage_payslip', '=', True), ('condition_select', '=', 'property_input')]",
        help="Salary rules used to reimburse this expense product on "
        "payslips. Only payslip input rules computed from an input value "
        "are allowed.",
    )

    @api.constrains("salary_rule_ids")
    def _check_salary_rule_ids(self):
        for template in self:
            for rule in template.salary_rule_ids:
                if (
                    not rule.input_usage_payslip
                    or rule.condition_select != "property_input"
                ):
                    raise ValidationError(_(
                        "The salary rule '%(rule)s' cannot be linked to the "
                        "expense product '%(product)s': only payslip input "
                        "rules computed from an input value are allowed.",
                        rule=rule.display_name,
                        product=template.display_name,
                    ))
