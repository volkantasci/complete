# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models  #


class HrPayslipLine(models.Model):  #
    _name = "hr.payslip.line"
    _description = "Payslip Line"
    _order = "sequence, id"

    slip_id = fields.Many2one("hr.payslip", required=True, ondelete="cascade", index=True)  #
    salary_rule_id = fields.Many2one(  #
        "hr.salary.rule", required=True, ondelete="restrict", index=True  #
    )
    version_id = fields.Many2one("hr.version", required=True, ondelete="restrict")  #
    employee_id = fields.Many2one(  #
        "hr.employee", required=True, ondelete="restrict", index=True  #
    )
    sequence = fields.Integer(default=10)  #
    code = fields.Char(related="salary_rule_id.code", store=True, index=True)  #
    name = fields.Char(
        compute="_compute_name", inverse="_inverse_name", store=True, string="Description"  #
    )
    custom_name = fields.Char(string="Custom Description")  #
    rate = fields.Float(string="Rate (%)", digits="Payroll Rate", default=100.0)  #
    amount = fields.Monetary(string="Amount")  #
    quantity = fields.Float(string="Quantity", digits="Payroll", default=1.0)  #
    total = fields.Monetary(
        compute="_compute_total", store=True, string="Total"  #
    )
    ytd = fields.Monetary(string="Year To Date")  #
    employer_cost = fields.Monetary(  #
        compute="_compute_employer_cost", store=True, string="Employer Cost"  #
    )
    explanation = fields.Text(string="Explanation")  #
    manually_modified = fields.Boolean(default=False)  #
    currency_id = fields.Many2one(  #
        related="slip_id.currency_id", store=True, string="Currency"  #
    )

    # Reporting dimensions
    date_from = fields.Date(related="slip_id.date_from", store=True)  #
    date_to = fields.Date(related="slip_id.date_to", store=True)  #
    company_id = fields.Many2one(
        related="slip_id.company_id", store=True, index=True, string="Company"  #
    )
    department_id = fields.Many2one(related="slip_id.department_id", store=True)  #
    job_id = fields.Many2one(related="slip_id.job_id", store=True)  #
    payslip_run_id = fields.Many2one(  #
        related="slip_id.payslip_run_id", store=True, index=True, string="Pay Run"  #
    )
    struct_id = fields.Many2one(related="slip_id.struct_id", store=True, string="Structure")  #

    # Display styling related from the rule  #
    appears_on_payslip = fields.Selection(related="salary_rule_id.appears_on_payslip")  #
    category_ids = fields.Many2many(related="salary_rule_id.category_ids")  #
    partner_id = fields.Many2one(related="salary_rule_id.partner_id")  #
    hide_amount = fields.Boolean(related="salary_rule_id.hide_amount")  #
    display_in_pdf_extra_info = fields.Boolean(  #
        related="salary_rule_id.display_in_pdf_extra_info"  #
    )
    color = fields.Integer(related="salary_rule_id.color")  #
    bold = fields.Boolean(related="salary_rule_id.bold")  #
    italic = fields.Boolean(related="salary_rule_id.italic")  #
    underline = fields.Boolean(related="salary_rule_id.underline")  #
    indented = fields.Boolean(related="salary_rule_id.indented")  #
    space_above = fields.Boolean(related="salary_rule_id.space_above")  #

    _slip_code_idx = models.Index("(slip_id, code)")  #

    # Fields a hand edit may change on a computation line (R19/W2).
    _MANUAL_EDIT_FIELDS = (  #
        "amount", "quantity", "rate", "custom_name", "name",  #
    )

    def _mark_manual_edit(self):  #
        """Flag edited lines and their draft payslips as hand modified."""
        lines = self.filtered(lambda line: not line.manually_modified)  #
        if lines:  #
            lines.write({"manually_modified": True})  #
        slips = self.mapped("slip_id").filtered(  #
            lambda slip: slip.state == "draft" and not slip.edited  #
        )  #
        if slips:  #
            slips.write({"edited": True})  #
        return True  #

    @api.depends("custom_name", "salary_rule_id", "salary_rule_id.name")  #
    def _compute_name(self):
        for line in self:
            line.name = line.custom_name or line.salary_rule_id.name  #

    def _inverse_name(self):
        if self.env.context.get("payslip_line_from_compute"):  #
            return
        for line in self:
            rule_name = line.salary_rule_id.name  #
            if line.name and line.name != rule_name:  #
                line.custom_name = line.name
                line.manually_modified = True  #
                if line.slip_id.state == "draft":  #
                    line.slip_id.edited = True  #
            elif line.custom_name and line.name == rule_name:  #
                line.custom_name = False  #

    @api.model_create_multi
    def create(self, vals_list):  #
        lines = super().create(vals_list)  #
        if not self.env.context.get("payslip_line_from_compute"):  #
            lines._mark_manual_edit()  #
        return lines  #

    def write(self, vals):  #
        result = super().write(vals)  #
        if (  #
            not self.env.context.get("payslip_line_from_compute")  #
            and set(vals) & set(self._MANUAL_EDIT_FIELDS)  #
            and "manually_modified" not in vals  #
        ):  #
            self._mark_manual_edit()  #
        return result  #


    @api.depends("amount", "quantity", "rate")  #
    def _compute_total(self):
        for line in self:
            factor = line.rate if line.rate is not None else 100.0  #
            total = line.amount * (line.quantity or 1.0) * factor / 100.0  #
            currency = line.slip_id.currency_id if line.slip_id else False  #
            line.total = currency.round(total) if currency else round(total, 2)  #

    @api.depends("total", "salary_rule_id", "salary_rule_id.appears_on_employee_cost_dashboard")  #
    def _compute_employer_cost(self):  #
        for line in self:
            if line.salary_rule_id.appears_on_employee_cost_dashboard:  #
                line.employer_cost = line.total  #
            else:
                line.employer_cost = 0.0

    def get_payslip_styling_dict(self):  #
        """Typography and visibility settings used by the payslip PDF."""  #
        self.ensure_one()
        return {
            "color": self.color,
            "title": self.salary_rule_id.title or self.name,  #
            "bold": self.bold,
            "underline": self.underline,
            "italic": self.italic,
            "indented": self.indented,
            "space_above": self.space_above,  #
            "hide_amount": self.hide_amount,  #
            "display_in_pdf_extra_info": self.display_in_pdf_extra_info,  #
        }
