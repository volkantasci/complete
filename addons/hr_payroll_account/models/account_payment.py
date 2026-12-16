# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class AccountPaymentPayroll(models.Model):
    _inherit = "account.payment"

    def _get_valid_payment_account_types(self):
        """Allow payroll payable and current liability account types."""
        parent = getattr(super(), "_get_valid_payment_account_types", None)
        allowed = list(parent()) if parent else []
        for account_type in ("liability_payable", "liability_current"):
            if account_type not in allowed:
                allowed.append(account_type)
        return allowed

    def _get_line_batch_key(self):
        """Also group payment lines by the employee bank account."""
        parent = getattr(super(), "_get_line_batch_key", None)
        base_key = parent() if parent else ()
        if not isinstance(base_key, tuple):
            base_key = (base_key,)
        return (*base_key, self.employee_bank_account_id.id)
