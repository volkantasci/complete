# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models  #


class HrSalaryRuleSection(models.Model):  #
    _name = "hr.salary.rule.section"  #
    _description = "Salary Input Section"  #
    _order = "sequence, name, id"

    name = fields.Char(required=True, translate=True)  #
    sequence = fields.Integer(default=10)  #
    struct_ids = fields.Many2many(  #
        "hr.payroll.structure",
        "hr_payroll_structure_rule_section_rel",  #
        "section_id",
        "structure_id",
        string="Pay Structures",
    )
