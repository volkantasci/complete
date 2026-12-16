# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models

_VALUE_TYPES = [
    ("fixed", "Fixed Value"),
    ("version", "Employee Version Field"),
    ("sum", "Sum of Benefits"),
    ("monthly_total", "Monthly Total"),
    ("payslip", "Payslip Line"),
]

_UOM_TYPES = [
    ("days", "Days"),
    ("percent", "Percent"),
    ("currency", "Currency"),
    ("length_metric_system", "Metric Length"),
]


class HrContractSalaryResumeCategory(models.Model):
    _name = "hr.contract.salary.resume.category"
    _description = "Salary Summary Category"
    _order = "sequence, id"

    name = fields.Char(string="Name", required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    description = fields.Text(string="Description")
    resume_ids = fields.One2many(
        "hr.contract.salary.resume",
        "category_id",
        string="Summary Rows",
    )


class HrContractSalaryResume(models.Model):
    _name = "hr.contract.salary.resume"
    _description = "Salary Summary Row"
    _order = "category_id, sequence, id"

    name = fields.Char(string="Name", required=True, translate=True)
    category_id = fields.Many2one(
        "hr.contract.salary.resume.category",
        string="Category",
        required=True,
        ondelete="cascade",
        index=True,
    )
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    value_type = fields.Selection(
        selection=_VALUE_TYPES,
        string="Value Type",
        required=True,
        default="fixed",
    )
    code = fields.Char(string="Code")
    fixed_value = fields.Float(string="Fixed Value", digits="Payroll")
    res_field_id = fields.Many2one(
        "ir.model.fields",
        string="Linked Field",
        domain=[("model", "in", ["hr.version", "hr.employee"])],
    )
    benefit_ids = fields.Many2many(
        "hr.contract.salary.benefit",
        relation="hr_contract_salary_resume_benefit_rel",
        column1="resume_id",
        column2="benefit_id",
        string="Benefits",
    )
    salary_rule_id = fields.Many2one(
        "hr.salary.rule",
        string="Salary Rule",
    )
    impacts_monthly_total = fields.Boolean(
        string="Impacts Monthly Total",
        default=True,
    )
    uom = fields.Selection(
        selection=_UOM_TYPES,
        string="Unit of Measure",
        default="currency",
    )
    description = fields.Html(string="Helper Text")
