# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models  #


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
            flagged = False
            for line in record.line_ids:
                if not record._sheet_has_pdf_report(line):
                    continue
                try:
                    line.action_generate_pdf()
                    flagged = True
                except Exception as err:  # noqa: BLE001 - report per-line generation errors  #
                    errors.append(f"{line.display_name}: {err}")  #
            record.pdf_error = "\n".join(errors) if errors else False  #
            if flagged:
                record._trigger_declaration_pdf_cron()
        return True

    def _get_pdf_report_for_sheet(self, sheet_model):  #
        """Return the first PDF report declared by the sheet's model, if any."""
        if not sheet_model:  #
            return self.env["ir.actions.report"]  #
        try:  #
            model = self.env[sheet_model]  #
        except KeyError:  #
            return self.env["ir.actions.report"]  #
        reports = self.env["ir.actions.report"].sudo().search([  #
            ("model", "=", sheet_model),  #
            ("report_type", "=", "qweb-pdf"),  #
        ])
        if reports:  #
            return reports  #
        report = getattr(model, "report_id", False)  #
        if report and report.report_type == "qweb-pdf":  #
            return report  #
        return self.env["ir.actions.report"]  #

    def _sheet_has_pdf_report(self, declaration):  #
        """True when the declaration's source sheet declares a PDF report."""
        return bool(self._get_pdf_report_for_sheet(declaration.res_model))  #

    def _trigger_declaration_pdf_cron(self):  #
        cron = self.env.ref(  #
            "hr_payroll.ir_cron_generate_payslip_pdfs", raise_if_not_found=False  #
        )  #
        if cron and cron.active:  #
            cron._trigger()  #
            return True
        return False

    def _cleanup_orphan_declarations(self):  #
        """Delete declarations whose sheet model or record no longer exists."""
        Declaration = self.env["hr.payroll.employee.declaration"].sudo()  #
        removed = Declaration  #
        for declaration in Declaration.search([]):  #
            model_name = declaration.res_model  #
            if not model_name:  #
                continue
            try:  #
                model = self.env[model_name]  #
            except KeyError:  #
                removed |= declaration  #
                continue
            if not model.browse(declaration.res_id).exists():  #
                removed |= declaration  #
        if removed:  #
            removed.unlink()  #
        return len(removed)  #

    def action_cleanup_orphan_declarations(self):  #
        self.ensure_one()
        self._cleanup_orphan_declarations()  #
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

    @api.model
    def _get_pdf_report_for_sheet(self, sheet_model):  #
        if not sheet_model:  #
            return self.env["ir.actions.report"]  #
        try:  #
            model = self.env[sheet_model]  #
        except KeyError:  #
            return self.env["ir.actions.report"]  #
        reports = self.env["ir.actions.report"].sudo().search([  #
            ("model", "=", sheet_model),  #
            ("report_type", "=", "qweb-pdf"),  #
        ])
        if reports:  #
            return reports  #
        report = getattr(model, "report_id", False)  #
        if report and report.report_type == "qweb-pdf":  #
            return report  #
        return self.env["ir.actions.report"]  #

    def _sheet_has_pdf_report(self, declaration):  #
        return bool(self._get_pdf_report_for_sheet(declaration.res_model))  #

    @api.model
    def _trigger_declaration_pdf_cron(self):  #
        cron = self.env.ref(  #
            "hr_payroll.ir_cron_generate_payslip_pdfs", raise_if_not_found=False  #
        )  #
        if cron and cron.active:  #
            cron._trigger()  #
            return True
        return False

    @api.model
    def _cleanup_orphan_declarations(self):  #
        removed = self  #
        for declaration in self.search([]):  #
            model_name = declaration.res_model  #
            if not model_name:  #
                continue
            try:  #
                model = self.env[model_name]  #
            except KeyError:  #
                removed |= declaration  #
                continue
            if not model.browse(declaration.res_id).exists():  #
                removed |= declaration  #
        if removed:  #
            removed.unlink()  #
        return len(removed)  #

    def _cleanup_records(self):  #
        return self._cleanup_orphan_declarations()  #

    def action_cleanup_orphan_declarations(self):  #
        self._cleanup_orphan_declarations()  #
        return True

    def action_generate_pdf(self):  #
        for declaration in self:
            has_report = bool(
                declaration._get_pdf_report_for_sheet(declaration.res_model)  #
            )
            if not has_report:  #
                continue
            declaration.write({
                "state": "pdf_to_generate",
                "pdf_to_generate": True,
                "declaration_error": False,
            })
            declaration._trigger_declaration_pdf_cron()  #
        return True
