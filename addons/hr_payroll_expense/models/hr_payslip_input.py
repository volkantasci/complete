# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class HrPayslipInputExpense(models.Model):
    _inherit = "hr.payslip.input"

    expense_id = (
        fields.Many2one(
            comodel_name="hr.expense",
            string="Expense",
            index=True,
            ondelete="set null",
            help="Expense reimbursed through this payslip input line.",
        )
    )
