# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class AccountMoveLinePayroll(models.Model):
    _inherit = "account.move.line"

    employee_bank_account_id = (
        fields.Many2one(
            comodel_name="res.partner.bank",
            string="Employee Bank Account",
            index=True,
            help="Bank account receiving the money of this payroll line.",
        )
    )
