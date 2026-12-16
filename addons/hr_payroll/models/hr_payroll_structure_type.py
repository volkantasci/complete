# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models  #
from odoo.exceptions import ValidationError  #


class HrPayrollStructureType(models.Model):  #
    _inherit = "hr.payroll.structure.type"  #

    name = fields.Char(required=True, translate=True)  #
    active = fields.Boolean(default=True)  #
    sequence = fields.Integer(default=10)  #
    default_schedule_pay = fields.Selection(  #
        selection=lambda self: self._get_selection_schedule_pay(),  #
        string="Scheduled Pay",
        default="monthly",
        required=True,
    )
    wage_type = fields.Selection(
        selection=[("monthly", "Monthly"), ("hourly", "Hourly")],  #
        string="Wage Type",
        required=True,
        default="monthly",
    )
    struct_ids = fields.One2many(
        "hr.payroll.structure", "type_id", string="Pay Structures"  #
    )
    default_struct_id = fields.Many2one(  #
        "hr.payroll.structure",
        string="Default Pay Structure",  #
        domain="[('type_id', '=', id)]",  #
        help="Structure proposed for employee versions and pay runs of this type.",  #
    )
    default_work_entry_type_id = fields.Many2one(  #
        "hr.work.entry.type",
        string="Default Work Entry Type",  #
        required=True,
        default=lambda self: self._default_work_entry_type_id(),  #
        help="Work entry type used when no more specific one applies to this type.",  #
    )
    allowed_work_entry_type_ids = fields.Many2many(  #
        "hr.work.entry.type",
        compute="_compute_allowed_work_entry_type_ids",  #
        string="Allowed Work Entry Types",  #
    )
    struct_type_count = fields.Integer(  #
        "Structure Count", compute="_compute_struct_type_count"  #
    )
    salary_benefits_ids = fields.One2many(  #
        "hr.contract.salary.benefit",
        "structure_type_id",
        string="Salary Benefits",
    )

    @api.model
    def _get_selection_schedule_pay(self):  #
        return [
            ("annually", "Annually"),
            ("semi-annually", "Semi-Annually"),  #
            ("quarterly", "Quarterly"),
            ("bi-monthly", "Bi-Monthly"),
            ("monthly", "Monthly"),
            ("semi-monthly", "Semi-Monthly"),  #
            ("bi-weekly", "Bi-Weekly"),
            ("weekly", "Weekly"),
            ("daily", "Daily"),
        ]

    @api.model
    def _default_work_entry_type_id(self):  #
        generic = self.env.ref(
            "hr_work_entry.generic_work_entry_type_attendance",  #
            raise_if_not_found=False,
        )
        if generic:
            return generic
        return self.env["hr.work.entry.type"].search([], limit=1)  #

    @api.depends("struct_ids")
    def _compute_struct_type_count(self):  #
        for stype in self:
            stype.struct_type_count = len(stype.struct_ids)  #

    @api.depends("default_work_entry_type_id", "struct_ids", "struct_ids.rule_ids")  #
    def _compute_allowed_work_entry_type_ids(self):  #
        for stype in self:
            types = self.env["hr.work.entry.type"]  #
            if stype.default_work_entry_type_id:  #
                types |= stype.default_work_entry_type_id  #
            stype.allowed_work_entry_type_ids = types  #

    def _check_country(self, vals):  #
        """Validate that structures kept with this type stay country-consistent."""  #
        for stype in self:
            structures = stype.struct_ids
            countries = structures.mapped("country_id")  #
            if len(countries) > 1:
                raise ValidationError(
                    self.env._(
                        "Pay structures of type '%(stype)s' span multiple countries.",  #
                        stype=stype.display_name,
                    )
                )
        return True
