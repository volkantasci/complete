# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models  #


class HrContractSalaryBenefitType(models.Model):  #
    _name = "hr.contract.salary.benefit.type"  #
    _description = "Salary Benefit Type"  #
    _order = "sequence, id"

    name = fields.Char(required=True, translate=True)  #
    periodicity = fields.Selection(  #
        selection=[("monthly", "Monthly"), ("yearly", "Yearly")],  #
        default="monthly",
        required=True,
    )
    sequence = fields.Integer(default=10)  #


class HrContractSalaryBenefit(models.Model):  #
    _name = "hr.contract.salary.benefit"  #
    _description = "Salary Benefit"  #
    _order = "sequence, id"

    name = fields.Char(required=True, translate=True)  #
    active = fields.Boolean(default=True)  #
    source = fields.Selection(
        selection=[("field", "Field"), ("rule", "Salary Rule")],  #
        default="field",
        required=True,
    )
    res_field_id = fields.Many2one(  #
        "ir.model.fields",
        string="Field",
        domain=[("model", "in", ["hr.version", "hr.employee"])],  #
    )
    cost_res_field_id = fields.Many2one(  #
        "ir.model.fields",
        string="Employer Cost Field",
        domain=[("model", "in", ["hr.version", "hr.employee"])],  #
    )
    field = fields.Char(string="Field Name")  #
    cost_field = fields.Char(string="Employer Cost Field Name")  #
    salary_rule_id = fields.Many2one(  #
        "hr.salary.rule", string="Salary Rule", ondelete="restrict"  #
    )
    sequence = fields.Integer(default=10)  #
    benefit_type_id = fields.Many2one(  #
        "hr.contract.salary.benefit.type",  #
        string="Benefit Type",
        required=True,
        ondelete="restrict",
    )
    structure_type_id = fields.Many2one(  #
        "hr.payroll.structure.type",
        string="Structure Type",
        required=True,
        ondelete="cascade",
    )
    country_id = fields.Many2one("res.country", string="Country")  #
    description = fields.Html()
    view_ids = fields.Many2many("ir.ui.view", string="Views")  #
    salary_rule_ids = fields.Many2many(  #
        "hr.salary.rule",
        "hr_contract_salary_benefit_salary_rule_rel",  #
        "benefit_id",
        "salary_rule_id",
        string="Salary Rules",
    )
