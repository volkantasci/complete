# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields as odoo_fields
from odoo import models as odoo_models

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


class SummarySidebarGroup(odoo_models.Model):
    _name = "hr.contract.salary.resume.category"
    _description = "Salary Summary Category"
    _order = "sequence, id"

    name = odoo_fields.Char(
        string='Name', required=True, translate=True
    )
    sequence = odoo_fields.Integer(default=10)
    active = odoo_fields.Boolean(default=True)
    description = odoo_fields.Text(string='Description')
    resume_ids = odoo_fields.One2many(
        "hr.contract.salary.resume",
        "category_id",
        string='Summary Rows',
    )


class SummarySidebarLine(odoo_models.Model):
    _name = "hr.contract.salary.resume"
    _description = "Salary Summary Row"
    _order = "category_id, sequence, id"

    name = odoo_fields.Char(
        string='Name', required=True, translate=True
    )
    category_id = odoo_fields.Many2one(
        "hr.contract.salary.resume.category",
        string='Category',
        required=True,
        ondelete="cascade",
        index=True,
    )
    sequence = odoo_fields.Integer(default=10)
    active = odoo_fields.Boolean(default=True)
    value_type = odoo_fields.Selection(
        selection=_VALUE_TYPES,
        string='Value Type',
        required=True,
        default="fixed",
    )
    code = odoo_fields.Char(string='Code')
    fixed_value = odoo_fields.Float(
        string='Fixed Value', digits="Payroll"
    )
    res_field_id = odoo_fields.Many2one(
        "ir.model.fields",
        string='Linked Field',
        domain=[("model", "in", ["hr.version", "hr.employee"])],
    )
    benefit_ids = odoo_fields.Many2many(
        "hr.contract.salary.benefit",
        relation="hr_contract_salary_resume_benefit_rel",
        column1="resume_id",
        column2="benefit_id",
        string='Benefits',
    )
    salary_rule_id = odoo_fields.Many2one(
        "hr.salary.rule",
        string='Salary Rule',
    )
    impacts_monthly_total = odoo_fields.Boolean(
        string='Impacts Monthly Total',
        default=True,
    )
    uom = odoo_fields.Selection(
        selection=_UOM_TYPES,
        string='Unit of Measure',
        default="currency",
    )
    description = odoo_fields.Html(string='Helper Text')
