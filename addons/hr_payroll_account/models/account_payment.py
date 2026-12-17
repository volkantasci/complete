# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class AccountPaymentPayroll(models.Model):
    _inherit = "account.payment"

    def _get_valid_payment_account_types(self):
        """Allow payroll payable accounts, plus current liabilities for payslip moves."""
        parent = getattr(super(), "_get_valid_payment_account_types", None)
        allowed = list(parent()) if parent else []
        if "liability_payable" not in allowed:
            allowed.append("liability_payable")
        ctx = self.env.context
        is_payroll_ctx = bool(ctx.get("hr_payroll_payment_register"))
        if not is_payroll_ctx and ctx.get("active_model") == "account.move":
            active_ids = ctx.get("active_ids") or (
                [ctx["active_id"]] if ctx.get("active_id") else []
            )
            if active_ids:
                moves = self.env["account.move"].sudo().browse(active_ids).exists()
                if moves.mapped("payslip_ids"):
                    is_payroll_ctx = True
        if is_payroll_ctx and "liability_current" not in allowed:
            allowed.append("liability_current")
        return allowed

    def _get_line_batch_key(self):
        """Also group payment lines by the employee bank account."""
        parent = getattr(super(), "_get_line_batch_key", None)
        base_key = parent() if parent else ()
        if not isinstance(base_key, tuple):
            base_key = (base_key,)
        return (*base_key, self.employee_bank_account_id.id)
