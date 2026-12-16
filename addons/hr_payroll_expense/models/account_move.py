# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


def _account_type(account):
    """Read the account type code from Odoo 20's field naming."""
    direct = getattr(account, "account_type", None)
    return direct or getattr(account, "internal_type", None)


class AccountMovePayslipExpense(models.Model):
    _inherit = "account.move"

    def _post(self, soft=True):
        outcome = super()._post(soft=soft)
        self._auto_reconcile_payslip_expenses()
        return outcome

    def _auto_reconcile_payslip_expenses(self):
        """Reconcile expense liability lines against payslip lines."""
        for move in self:
            if move.state != "posted" or not move.payslip_ids:
                continue
            for slip in move.payslip_ids:
                for expense in slip.expense_ids:
                    expense_move = expense._get_expense_account_move()
                    if not expense_move or expense_move == move:
                        continue
                    self._reconcile_payable_lines(expense_move, move)

    def _reconcile_payable_lines(self, expense_move, payslip_move):
        """Fully reconcile balanced payable buckets of both moves."""
        every_line = expense_move.line_ids + payslip_move.line_ids
        touched_accounts = every_line.mapped("account_id")
        for account in touched_accounts:
            if _account_type(account) != "liability_payable":
                continue
            open_lines = every_line.filtered(
                lambda line, ledger=account: (
                    line.account_id == ledger and not line.reconciled
                )
            )
            debit_sum = sum(open_lines.mapped("debit"))
            credit_sum = sum(open_lines.mapped("credit"))
            if not open_lines or abs(debit_sum - credit_sum) > 0.005:
                continue
            open_lines.full_reconcile()

    def unlink(self):
        # Remove payslip references before deleting the move.
        self.mapped("payslip_ids").write({"move_id": False})
        return super().unlink()
