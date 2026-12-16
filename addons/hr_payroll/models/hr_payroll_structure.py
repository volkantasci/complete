# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models  #
from odoo.exceptions import UserError  #


class HrPayrollStructure(models.Model):  #
    _name = "hr.payroll.structure"  #
    _description = "Pay Structure"  #
    _order = "sequence, name, id"

    name = fields.Char(required=True, translate=True)  #
    sequence = fields.Integer(default=10)  #
    code = fields.Char()
    active = fields.Boolean(default=True)  #
    type_id = fields.Many2one(
        "hr.payroll.structure.type",
        string="Structure Type",
        required=True,
        index=True,
        ondelete="restrict",
    )
    country_id = fields.Many2one("res.country", string="Country")  #
    country_code = fields.Char(related="country_id.code", string="Country Code")  #
    note = fields.Html()
    rule_ids = fields.Many2many(
        "hr.salary.rule",
        "hr_payroll_structure_hr_salary_rule_rel",  #
        "structure_id",
        "salary_rule_id",
        string="Salary Rules",
    )
    report_id = fields.Many2one(
        "ir.actions.report",
        string="Payslip Template",
        default=lambda self: self._get_default_report_id(),  #
        domain=[("model", "=", "hr.payslip")],  #
    )
    payslip_name = fields.Char(translate=True, help="Custom payslip document name.")  #
    hide_basic_on_pdf = fields.Boolean(  #
        help="Hide the basic salary line on the printed payslip."  #
    )
    use_worked_day_lines = fields.Boolean(default=True)  #
    schedule_pay = fields.Selection(  #
        related="type_id.default_schedule_pay", string="Scheduled Pay"  #
    )
    ytd_computation = fields.Boolean(  #
        string="Year To Date Computation",  #
        default=False,
        help="Accumulate year-to-date totals on payslip lines from validated payslips.",  #
    )
    version_properties_definition = fields.PropertiesDefinition(  #
        "Version Properties Definition"  #
    )
    employee_type_ids = fields.Many2many(  #
        "hr.employee.type", string="Employee Types"  #
    )

    @api.model
    def _get_default_report_id(self):  #
        return self.env.ref("hr_payroll.action_report_payslip", raise_if_not_found=False)  #

    @api.model
    def _get_default_rule_ids(self):  #
        """Default salary rules attached to newly created structures."""  #
        xmlids = (
            "default_basic_salary_rule",
            "default_gross_salary_rule",
            "default_deduction_salary_rule",  #
            "default_attachment_of_salary_rule",  #
            "default_assignment_of_salary_rule",  #
            "default_child_support",
            "default_reimbursement_salary_rule",  #
            "default_net_salary",
        )
        rules = self.env["hr.salary.rule"]  #
        for xmlid in xmlids:
            rule = self.env.ref(f"hr_payroll.{xmlid}", raise_if_not_found=False)  #
            if rule:
                rules |= rule
        return rules

    @api.model
    def _get_domain_report(self):
        return [("model", "=", "hr.payslip")]  #

    def _sync_properties_to_definition(self):  #
        """Rebuild the employee version property definition from input rules."""  #
        for structure in self:
            definition = {}
            for rule in structure.rule_ids.filtered(  #
                lambda r: r.input_usage_employee or r.input_usage_payslip  #
            ):
                definition[rule.code] = {
                    "string": rule.name,
                    "help": rule.user_instructions or rule.note or "",  #
                    "type": "float",
                    "default": rule.input_default_value or 0.0,  #
                }
            structure.version_properties_definition = definition  #
        return True

    @api.ondelete(at_uninstall=False)  #
    def _unlink_except_payslips(self):  #
        for structure in self:
            if structure.env["hr.payslip"].search_count([("struct_id", "=", structure.id)]):  #
                raise UserError(
                    self.env._(
                        "Pay structure '%(name)s' is used by existing payslips "  #
                        "and cannot be deleted.",
                        name=structure.display_name,
                    )
                )
            run_used = structure.env["hr.payslip.run"].search_count([  #
                ("structure_id", "=", structure.id)  #
            ])
            if run_used:
                raise UserError(
                    self.env._(
                        "Pay structure '%(name)s' is used by existing pay runs "  #
                        "and cannot be deleted.",
                        name=structure.display_name,
                    )
                )
