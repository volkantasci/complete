# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class AccountPaymentPayroll(models.Model):
    _inherit = "account.payment"

    def _get_valid_payment_account_types(self):
        """Include payroll payable/current liability account types."""
        parent = getattr(super(), "_get_valid_payment_account_types", None)
        account_types = list(parent()) if parent else []
        for account_type in ("liability_payable", "liability_current"):
            if account_type not in account_types:
                account_types.append(account_type)
        return account_types

    def _get_line_batch_key(self):
        """Group payment lines by employee bank account for payroll runs."""
        parent = getattr(super(), "_get_line_batch_key", None)
        key = parent() if parent else ()
        if not isinstance(key, tuple):
            key = (key,)
        return (*key, self.employee_bank_account_id.id)
