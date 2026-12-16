# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


def _account_type(account):
    """Read the account type code from Odoo 20's field naming."""
    direct = getattr(account, "account_type", None)
    return direct or getattr(account, "internal_type", None)


class HrExpensePayslip(models.Model):
    _inherit = "hr.expense"

    payment_mode = fields.Selection(
        selection_add=[("payslip_account", "Employee (Payslip)")],
        ondelete={"payslip_account": "set default"},
    )
    refund_in_payslip = (
        fields.Boolean(
            string="Reimburse In Next Payslip",
            copy=False,
            help="Put this expense onto the employee's next computed payslip.",
        )
    )
    payslip_id = (
        fields.Many2one(
            comodel_name="hr.payslip",
            string="Payslip",
            readonly=True,
            copy=False,
            index=True,
            ondelete="set null",
        )
    )

    @api.depends("payslip_id")
    def _compute_is_editable(self):
        base = super()
        base._compute_is_editable()
        for expense in self:
            if expense.payslip_id:
                expense.is_editable = False

    @api.depends("payslip_id.state")
    def _compute_state(self):
        super()._compute_state()
        for expense in self:
            slip = expense.payslip_id
            if slip and slip.state in ("validated", "paid"):
                expense.state = "paid" if slip.state == "paid" else "posted"

    def _get_correct_salary_rule_per_expense(
        self,
        structure,
    ):
        """Pick the product salary rules usable for this expense."""
        self.ensure_one()
        empty_rules = self.env["hr.salary.rule"]
        product = self.product_id
        if not product or not structure:
            return empty_rules
        active_rules = product.salary_rule_ids.filtered(
            lambda rule: rule.active
        )
        structure_rules = active_rules.filtered(
            lambda rule: structure.id in rule.struct_ids.ids
        )
        return structure_rules.filtered(
            lambda rule: rule.account_debit
            and _account_type(rule.account_debit) == "liability_payable"
            and getattr(rule.account_debit, "reconcile", False)
        )

    def _get_payslip_amount(self):
        """Amount reimbursed through the payslip input line."""
        self.ensure_one()
        for field_name in ("total_amount", "total_amount_currency", "total"):
            if field_name in self._fields and self[field_name]:
                return self[field_name]
        quantity = self.quantity if "quantity" in self._fields else 1.0
        price = self.price_unit if "price_unit" in self._fields else 0.0
        return price * (quantity or 1.0)

    def _get_expense_account_move(self):
        """Return the expense's own journal entry, when present."""
        self.ensure_one()
        sheet_field = "expense_sheet_id"
        if sheet_field not in self._fields or not self[sheet_field]:
            return self.env["account.move"].browse()
        sheet = self[sheet_field]
        if "account_move_id" in sheet._fields:
            return sheet.account_move_id
        return self.env["account.move"].browse()

    def _create_move(self):
        """Return the entry reimbursing this expense."""
        self.ensure_one()
        if self.payslip_id:
            return self.payslip_id.move_id
        return self.env["account.move"].browse()

    def action_remove_from_payslip(
        self,
    ):
        for expense in self:
            slip = expense.payslip_id
            if slip:
                matching = slip.input_line_ids.filtered(
                    lambda line, expense_id=expense.id: (
                        line.expense_id.id == expense_id
                    )
                )
                matching.unlink()
            expense.write({"payslip_id": False, "refund_in_payslip": True})

    def action_open_payslip(
        self,
    ):
        self.ensure_one()
        if not self.payslip_id:
            return
        return {
            "type": "ir.actions.act_window",
            "res_model": "hr.payslip",
            "res_id": self.payslip_id.id,
            "view_mode": "form",
        }

    def action_report_in_next_payslip(self):
        """Flag the selected expenses for reimbursement next payslip."""
        for expense in self:
            expense.write(
                {
                    "payment_mode": "payslip_account",
                    "refund_in_payslip": True,
                }
            )
        return True
