# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models  #
from odoo.exceptions import AccessError, UserError, ValidationError  #


class HrSalaryRule(models.Model):  #
    _name = "hr.salary.rule"
    _description = "Salary Rule"
    _order = "sequence, code, id"

    name = fields.Char(required=True, translate=True)  #
    code = fields.Char(required=True, index=True)  #
    struct_ids = fields.Many2many(  #
        "hr.payroll.structure",
        "hr_payroll_structure_hr_salary_rule_rel",  #
        "salary_rule_id",
        "structure_id",
        string="Pay Structures",
        required=True,
        index=True,
    )
    country_id = fields.Many2one("res.country", string="Country")  #
    country_code = fields.Char(related="country_id.code", string="Country Code")  #
    sequence = fields.Integer(required=True, default=5)  #
    quantity = fields.Char(default="1.0")  #
    category_ids = fields.Many2many(  #
        "hr.salary.rule.category",
        "hr_salary_rule_category_rel",  #
        "salary_rule_id",
        "category_id",
        string="Categories",
    )
    active = fields.Boolean(default=True)  #
    appears_on_payslip = fields.Selection(  #
        selection=[
            ("always", "Always"),
            ("never", "Never"),
            ("non_zero", "Non Zero"),
        ],
        string="Appears On Payslip",
        default="always",
    )
    appears_on_employee_cost_dashboard = fields.Boolean(  #
        string="Contributes To Employer Cost",  #
        default=False,
        help="Include this rule's amount in employer cost dashboards and headcount.",  #
    )
    condition_select = fields.Selection(  #
        selection=[
            ("none", "Always Present"),
            ("property_input", "Input Value"),  #
            ("domain", "Domain"),
            ("python", "Python Expression"),  #
        ],
        string="Condition Type",
        default="none",
    )
    condition_python = fields.Text(  #
        string="Python Condition",
        help="True when the rule applies. Evaluated with the payslip local dictionary.",  #
    )
    condition_domain = fields.Char(  #
        string="Domain Condition",
        help="Domain matched against employee versions when the rule applies.",  #
    )
    amount_select = fields.Selection(  #
        selection=[
            ("percentage", "Percentage"),
            ("property_input", "Input Value"),  #
            ("fix", "Fixed Amount"),
            ("code", "Python Code"),
        ],
        string="Amount Type",
        default="fix",
    )
    amount_fix = fields.Float(string="Fixed Amount", digits="Payroll")  #
    amount_percentage = fields.Float(string="Percentage", digits="Payroll Rate")  #
    amount_percentage_base = fields.Char(  #
        string="Percentage Base",
        help="Python expression returning the base amount, e.g. result_rules['GROSS'].",  #
    )
    amount_python_compute = fields.Text(  #
        string="Python Code",
        help="Expression computing the amount from the payslip local dictionary.",  #
    )
    partner_id = fields.Many2one(
        "res.partner",
        string="Partner",
        help="Contribution partner registered by this rule.",  #
    )
    note = fields.Html()

    # PDF typography
    color = fields.Integer(string="Color Index")  #
    title = fields.Char(string="PDF Title")  #
    bold = fields.Boolean(string="Bold")  #
    underline = fields.Boolean(string="Underline")  #
    italic = fields.Boolean(string="Italic")  #
    indented = fields.Boolean(string="Indented")  #
    space_above = fields.Boolean(string="Space Above")  #
    hide_amount = fields.Boolean(string="Hide Amount")  #
    display_in_pdf_extra_info = fields.Boolean(  #
        string="Display In PDF Extra Info", default=True  #
    )

    # Input configuration
    input_name = fields.Char(
        string="Input Label",
        help="Label shown when the rule collects an input value.",  #
    )
    input_usage_employee = fields.Boolean(  #
        string="Inputtable On Employee",  #
        default=False,
        help="Expose the rule as a configurable value on employee versions.",  #
    )
    input_usage_payslip = fields.Boolean(  #
        string="Inputtable On Payslip",  #
        default=False,
        help="Allow adding payslip input lines referencing this rule.",  #
    )
    input_default_value = fields.Float(  #
        string="Default Input Value", digits="Payroll Rate"  #
    )
    input_selected_by_default = fields.Boolean(  #
        string="Selected By Default", default=False  #
    )
    input_section = fields.Many2one(  #
        "hr.salary.rule.section", string="Input Section"  #
    )
    input_suffix = fields.Char(string="Input Suffix")  #
    input_used_in_definition = fields.Boolean(  #
        string="Used In Version Definition", default=True  #
    )
    user_instructions = fields.Html(string="User Instructions")  #

    explanation_template = fields.Text(  #
        string="Explanation Template",  #
        help="Template rendered in calculation explanations, e.g. 'GROSS * 10%'.",  #
    )
    round_of_computation = fields.Integer(  #
        string="Computation Round",
        default=0,
        help="Rules are evaluated by ascending round, then by sequence.",  #
    )
    modified_by_user = fields.Boolean(  #
        string="Modified By User", default=False, readonly=True  #
    )
    created_by_user = fields.Boolean(  #
        string="Created By User", default=False, readonly=True  #
    )

    @api.constrains("code", "struct_ids")  #
    def _check_unique_code_per_struct(self):  #
        for rule in self:
            for structure in rule.struct_ids:  #
                others = self.search([
                    ("code", "=", rule.code),
                    ("struct_ids", "in", [structure.id]),  #
                    ("id", "!=", rule.id),
                ])
                if others:
                    raise ValidationError(
                        self.env._(
                            "Rule code '%(code)s' already exists in pay structure '%(struct)s'.",  #
                            code=rule.code,
                            struct=structure.display_name,  #
                        )
                    )

    def _check_payroll_manager_only(self):
        if not self.env.user.has_group("hr_payroll.group_hr_payroll_manager"):  #
            raise AccessError(
                self.env._(
                    "Only payroll managers may perform this action."
                )
            )
        return True

    @api.model
    def _name_search(self, name="", domain=None, operator="ilike", limit=100, order=None):  #
        """R16: search salary rules by name or code."""
        domain = list(domain or [])  #
        if name:
            domain = ["|", ("name", operator, name), ("code", operator, name)] + domain  #
        return self._search(domain, limit=limit, order=order)  #

    def action_reset_rule(self):
        """R16: Payroll Manager only; reload the rule from payroll data files."""
        self._check_payroll_manager_only()  #
        return self._reload_from_data_files()  #

    def _reload_from_data_files(self):
        """Reload only the XML record of these rules and unarchive them."""
        xml_ids = []
        imd = self.env["ir.model.data"].sudo()  #
        for rule in self:
            row = imd.search([  #
                ("model", "=", self._name),
                ("res_id", "=", rule.id),  #
                ("module", "=", "hr_payroll"),  #
            ], limit=1)
            if not row:  #
                raise UserError(
                    self.env._(
                        "Salary rule '%(name)s' is not defined in the payroll data "
                        "and cannot be reset.",
                        name=rule.display_name,
                    )
                )
            xml_ids.append(row.id)
        if not xml_ids:  #
            return True
        data_files = self.env["hr.payslip"]._get_data_files_to_update()  #
        for rule in self:  #
            rule.write({"active": True})  #
        reloaded = set()
        for relative_path in data_files:  #
            module_name, _sep, sub_path = relative_path.partition("/")  #
            if module_name != "hr_payroll":  #
                continue
            path = self.env["hr.payslip"]._get_data_file_absolute_path(relative_path)  #
            if not path:  #
                continue
            self.env["hr.payslip"]._reload_payroll_data_files([relative_path])  #
            reloaded.add(relative_path)  #
        if not reloaded:  #
            self.env["hr.payslip"]._reload_payroll_data_files(  #
                [f for f in data_files if f.startswith("hr_payroll/")]  #
            )  #
        return True

    def unlink_salary_rule(self):
        """Delete rules, guarding rules already used by payslip lines."""  #
        used = self.env["hr.payslip.line"].search_count(  #
            [("salary_rule_id", "in", self.ids)]  #
        )
        if used:
            raise ValidationError(
                self.env._(
                    "Salary rules used by existing payslip lines cannot be deleted. "  #
                    "Archive them instead."
                )
            )
        return self.unlink()
