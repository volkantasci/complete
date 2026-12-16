# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models  #


class HrPayrollDeclarationMixin(models.AbstractModel):  #
    _name = "hr.payroll.declaration.mixin"  #
    _description = "Payroll Declaration Mixin"  #

    year = fields.Integer(default=lambda self: fields.Date.context_today(self).year)  #
    company_id = fields.Many2one(
        "res.company",
        default=lambda self: self.env.company,  #
    )
    line_ids = fields.Many2many(
        "hr.payroll.employee.declaration",  #
        compute="_compute_declaration_lines",  #
        string="Declarations",
    )
    lines_count = fields.Integer(compute="_compute_declaration_lines")  #
    pdf_error = fields.Text(string="PDF Error")  #

    def _compute_declaration_lines(self):  #
        Declaration = self.env["hr.payroll.employee.declaration"]  #
        for record in self:
            lines = Declaration.search([
                ("res_model", "=", record._name),  #
                ("res_id", "in", record.ids),
            ])
            record.line_ids = lines
            record.lines_count = len(lines)  #

    def action_generate_declarations(self):  #
        for record in self:
            errors = []
            for line in record.line_ids:
                try:
                    line.action_generate_pdf()
                except Exception as err:  # noqa: BLE001 - report per-line generation errors  #
                    errors.append(f"{line.display_name}: {err}")  #
            record.pdf_error = "\n".join(errors) if errors else False  #
        return True

    def action_open_declarations(self):  #
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",  #
            "name": self.env._("Employee Declarations"),  #
            "res_model": "hr.payroll.employee.declaration",  #
            "view_mode": "list,form",
            "domain": [("res_model", "=", self._name), ("res_id", "in", self.ids)],  #
        }

    def action_generate_pdf(self):  #
        return self.action_generate_declarations()  #


class HrPayrollEmployeeDeclaration(models.Model):  #
    _name = "hr.payroll.employee.declaration"  #
    _description = "Employee Payroll Declaration"  #
    _order = "id desc"

    res_model = fields.Char(required=True, string="Related Model")  #
    res_id = fields.Many2oneReference(  #
        string="Related Record", model_field="res_model", required=True  #
    )
    employee_id = fields.Many2one(  #
        "hr.employee", required=True, index=True, ondelete="restrict"  #
    )
    version_id = fields.Many2one("hr.version", ondelete="restrict")  #
    company_id = fields.Many2one(
        "res.company",
        required=True,
        index=True,
        default=lambda self: self.env.company,  #
    )
    pdf_file = fields.Binary(string="PDF File", attachment=True)  #
    pdf_filename = fields.Char(string="PDF Filename")  #
    pdf_to_generate = fields.Boolean(default=False)  #
    state = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("pdf_to_generate", "PDF To Generate"),  #
            ("pdf_generated", "PDF Generated"),  #
            ("error", "Error"),
        ],
        default="draft",
    )
    declaration_error = fields.Text(string="Declaration Error")  #

    _employee_declaration_uniq = models.UniqueIndex(  #
        "(employee_id, res_model, res_id)",  #
        "An employee declaration must be unique per employee and source record.",  #
    )

    def action_generate_pdf(self):  #
        for declaration in self:
            declaration.write({
                "state": "pdf_to_generate",
                "pdf_to_generate": True,
                "declaration_error": False,
            })
        return True
