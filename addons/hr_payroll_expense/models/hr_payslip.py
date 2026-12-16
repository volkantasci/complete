# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models


class HrPayslipExpense(models.Model):
    _inherit = "hr.payslip"

    expense_ids = fields.One2many(
        comodel_name="hr.expense",
        inverse_name="payslip_id",
        string="Expenses",
    )
    expenses_count = fields.Integer(
        string="Expenses Count",
        compute="_compute_expenses_count",
    )

    @api.depends("expense_ids")
    def _compute_expenses_count(self):
        for slip in self:
            slip.expenses_count = len(slip.expense_ids)

    def compute_sheet(self):
        # Link expenses and rebuild their input lines before computing so
        # the reimbursement lands in the current computation.
        for slip in self:
            slip._link_expenses_to_payslip()
            slip._update_expense_input_line_ids()
        return super().compute_sheet()

    def action_payslip_cancel(self):
        self._detach_expenses()
        return super().action_payslip_cancel()

    def action_payslip_draft(self):
        self._detach_expenses()
        return super().action_payslip_draft()

    def _detach_expenses(self):
        for slip in self:
            expenses = slip.expense_ids
            if expenses:
                expenses.write({"payslip_id": False, "refund_in_payslip": True})

    def _link_expenses_to_payslip(self):
        expense_env = self.env["hr.expense"]
        for slip in self:
            expenses = expense_env.search([
                ("employee_id", "=", slip.employee_id.id),
                ("company_id", "=", slip.company_id.id),
                ("payment_mode", "=", "payslip_account"),
                ("refund_in_payslip", "=", True),
                ("payslip_id", "=", False),
                ("state", "=", "approved"),
            ])
            if expenses:
                expenses.write({"payslip_id": slip.id})

    def _update_expense_input_line_ids(self):
        for slip in self:
            stale = slip.input_line_ids.filtered(
                lambda line, slip_id=slip.id: (
                    line.expense_id and line.expense_id.payslip_id.id != slip_id
                )
            )
            if stale:
                stale.unlink()
            for expense in slip.expense_ids:
                rule = expense._get_correct_salary_rule_per_expense(
                    slip.struct_id
                )
                if not rule:
                    continue
                amount = expense._get_payslip_amount()
                line = slip.input_line_ids.filtered(
                    lambda ln, expense_id=expense.id: (
                        ln.expense_id.id == expense_id
                    )
                )
                if line:
                    line.write({
                        "salary_rule_id": rule.id,
                        "amount": amount,
                        "name": expense.name,
                    })
                else:
                    self.env["hr.payslip.input"].create({
                        "payslip_id": slip.id,
                        "salary_rule_id": rule.id,
                        "expense_id": expense.id,
                        "amount": amount,
                        "name": expense.name,
                    })

    def action_open_expenses(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Expenses"),
            "res_model": "hr.expense",
            "view_mode": "list,form",
            "domain": [("payslip_id", "=", self.id)],
            "context": {"default_payslip_id": self.id, "create": False},
        }
