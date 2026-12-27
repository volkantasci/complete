# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models
from odoo.exceptions import UserError


class HrExpenseRefuseWizardPayslip(models.TransientModel):
    _inherit = "hr.expense.refuse.wizard"

    def action_refuse(self):
        if any(
            expense.state not in ("submitted", "approved")
            and not (
                expense.payslip_id
                and expense.payslip_id.state in ("validated", "paid")
            )
            for expense in self.expense_ids
        ):
            raise UserError(
                self.env._(
                    "All expenses must be in Submitted or Approved state to "
                    "perform this action."
                )
            )
        self.expense_ids._do_refuse(self.reason)
        return {"type": "ir.actions.act_window_close"}
