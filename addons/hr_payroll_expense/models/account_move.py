# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


def _account_type(account):
    """Return the account type code across Odoo 20 field naming."""
    return getattr(account, "account_type", None) or getattr(
        account, "internal_type", None
    )


class AccountMovePayslipExpense(models.Model):
    _inherit = "account.move"

    def _post(self, soft=True):
        res = super()._post(soft=soft)
        self._auto_reconcile_payslip_expenses()
        return res

    def _auto_reconcile_payslip_expenses(self):
        """Reconcile expense liability lines with payslip entry lines."""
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
        """Full-reconcile balanced payable-account buckets of both entries."""
        all_lines = expense_move.line_ids + payslip_move.line_ids
        accounts = all_lines.mapped("account_id")
        for account in accounts:
            if _account_type(account) != "liability_payable":
                continue
            lines = all_lines.filtered(
                lambda line, account=account: (
                    line.account_id == account and not line.reconciled
                )
            )
            debit = sum(lines.mapped("debit"))
            credit = sum(lines.mapped("credit"))
            if not lines or abs(debit - credit) > 0.005:
                continue
            lines.full_reconcile()

    def unlink(self):
        # Detach payslip links before removing the entry.
        self.mapped("payslip_ids").write({"move_id": False})
        return super().unlink()
