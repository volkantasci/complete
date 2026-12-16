# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class HrEmployeePayrollHelper(models.Model):
    _inherit = "hr.employee"

    def _get_payroll_bank_account(self):
        """Return the employee salary bank account when one exists."""
        for field_name in ("bank_account_id", "personal_bank_account_id"):
            if field_name in self._fields:
                account = self[field_name]
                if account:
                    return account
        if "bank_account_ids" in self._fields and self.bank_account_ids:
            return self.bank_account_ids[:1]
        contact = self.work_contact_id
        if contact:
            return contact.bank_ids[:1]
        return self.env["res.partner.bank"].browse()
