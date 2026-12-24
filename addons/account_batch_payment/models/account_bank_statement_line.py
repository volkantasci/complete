# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Unreconciliation of batch payments linked to bank statement lines."""

from odoo import models


class AccountBankStatementLineBatch(models.Model):
    _inherit = "account.bank.statement.line"

    def _collect_linked_payments(self):
        self.ensure_one()
        payments = self.payment_ids
        move = self.move_id
        matched_lines = (
            move.line_ids.matched_debit_ids.debit_move_id
            | move.line_ids.matched_debit_ids.credit_move_id
            | move.line_ids.matched_credit_ids.debit_move_id
            | move.line_ids.matched_credit_ids.credit_move_id
        ) - move.line_ids
        payments |= matched_lines.move_id.mapped("origin_payment_id")
        return payments.exists()

    def _reset_linked_payments(self, payments):
        for payment in payments.exists():
            if payment.state == "draft":
                continue
            payment.action_draft()
            payment.with_context(bypass_online_status=True).action_post()

    def delete_reconciled_line(self, line_id):
        payments = self._collect_linked_payments()
        result = super().delete_reconciled_line(line_id)
        self._reset_linked_payments(payments)
        return result

    def action_undo_reconciliation(self):
        payments = self.env["account.payment"]
        for line in self:
            payments |= line._collect_linked_payments()
        result = super().action_undo_reconciliation()
        self._reset_linked_payments(payments)
        return result
