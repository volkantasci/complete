# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class HrPayslipRunAccount(models.Model):
    _inherit = "hr.payslip.run"

    move_id = (
        fields.Many2one(
            comodel_name="account.move",
            string="Journal Entry",
            readonly=True,
            copy=False,
            index=True,
        )
    )
    move_state = (
        fields.Selection(
            related="move_id.state",
            string="Entry Status",
        )
    )
    batch_payroll_move_lines = (
        fields.Boolean(
            related="company_id.batch_payroll_move_lines",
            string="Batch Payroll Journal Items",
        )
    )

    def action_validate(self):
        outcome = super().action_validate()
        # Batch mode creates one consolidated entry for the whole run.
        for run in self:
            if run.move_id or not run.company_id.batch_payroll_move_lines:
                continue
            done_slips = run.slip_ids.filtered(
                lambda slip: slip.state in ("validated", "paid")
            )
            if not done_slips:
                continue
            move_values = done_slips._get_account_move_vals(
                name=run.name or None
            )
            move = self.env["account.move"].create(move_values)
            run.move_id = move.id
            done_slips.write({"move_id": move.id})
        return outcome

    def action_open_move(self):
        self.ensure_one()
        if not self.move_id:
            return
        return {
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "res_id": self.move_id.id,
            "view_mode": "form",
        }

    def action_preview_account_move(self):
        """Open the Preview of Journal Entry wizard for the whole run."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": "Preview of Journal Entry",
            "res_model": "mock.account.move.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_payslip_ids": self.slip_ids.ids},
        }
