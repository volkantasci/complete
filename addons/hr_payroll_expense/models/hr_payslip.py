# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models


class HrPayslipExpense(models.Model):
    _inherit = "hr.payslip"

    expense_ids = (
        fields.One2many(
            comodel_name="hr.expense",
            inverse_name="payslip_id",
            string="Expenses",
        )
    )
    expenses_count = (
        fields.Integer(
            string="Expenses Count",
            compute="_compute_expenses_count",
        )
    )

    @api.depends("expense_ids")
    def _compute_expenses_count(
        self,
    ):
        for slip in self:
            slip.expenses_count = len(slip.expense_ids)

    @api.model_create_multi
    def create(self, vals_list):
        slips = super().create(vals_list)
        for slip in slips:
            if slip.state == "draft" and slip.employee_id:
                slip._link_expenses_to_payslip()
                slip._update_expense_input_line_ids()
        return slips

    def compute_sheet(self):
        # Link expenses and rebuild input lines before computing, so the
        # reimbursement lands in this computation.
        for slip in self:
            slip._link_expenses_to_payslip()
            slip._update_expense_input_line_ids()
        parent_result = super().compute_sheet()
        return parent_result

    def action_payslip_cancel(
        self,
    ):
        self._detach_expenses()
        parent_result = super().action_payslip_cancel()
        return parent_result

    def action_payslip_draft(
        self,
    ):
        parent_result = super().action_payslip_draft()
        for slip in self:
            slip._link_expenses_to_payslip()
            slip._update_expense_input_line_ids()
        return parent_result

    def _detach_expenses(self):
        for slip in self:
            linked = slip.expense_ids
            if linked:
                linked.with_context(
                    skip_expense_payslip_sync=True
                ).sudo().write(
                    {"payslip_id": False, "refund_in_payslip": True}
                )

    def _link_expenses_to_payslip(self):
        expense_model = self.env["hr.expense"]
        for slip in self:
            if slip.state != "draft":
                continue
            pending = expense_model.sudo().search(
                [
                    ("employee_id", "=", slip.employee_id.id),
                    ("company_id", "=", slip.company_id.id),
                    ("payment_mode", "=", "payslip_account"),
                    ("refund_in_payslip", "=", True),
                    ("payslip_id", "=", False),
                    ("state", "in", ("approved", "posted")),
                ]
            )
            for expense in pending:
                expense._sync_with_draft_payslip()

    def _update_expense_input_line_ids(self):
        for slip in self:
            outdated = slip.input_line_ids.filtered(
                lambda line, slip_id=slip.id: (
                    line.expense_id
                    and line.expense_id.payslip_id.id != slip_id
                )
            )
            if outdated:
                outdated.unlink()
            for expense in slip.expense_ids:
                rule = expense._get_correct_salary_rule_per_expense(
                    slip.struct_id
                )
                if not rule:
                    continue
                amount = expense._get_payslip_amount()
                existing = slip.input_line_ids.filtered(
                    lambda line, expense_id=expense.id: (
                        line.expense_id.id == expense_id
                    )
                )
                values = {
                    "salary_rule_id": rule.id,
                    "amount": amount,
                    "name": expense.name,
                }
                if existing:
                    existing.write(values)
                else:
                    self.env["hr.payslip.input"].create(
                        {
                            "payslip_id": slip.id,
                            "expense_id": expense.id,
                            **values,
                        }
                    )

    def action_open_expenses(
        self,
    ):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Expenses"),
            "res_model": "hr.expense",
            "view_mode": "list,form",
            "domain": [("payslip_id", "=", self.id)],
            "context": {
                "default_payslip_id": self.id,
                "create": False,
            },
        }