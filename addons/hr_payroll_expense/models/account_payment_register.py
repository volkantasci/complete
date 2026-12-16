# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class AccountPaymentRegisterPayslip(models.TransientModel):
    _inherit = 'account.payment.register'

    is_already_paid_through_a_payslip = (
        fields.Boolean(
            string="Already Paid Through a Payslip",
            compute="_compute_is_already_paid_through_a_payslip",
        )
    )

    @api.depends("company_id")
    def _compute_is_already_paid_through_a_payslip(
        self,
    ):
        for wizard in self:
            wizard.is_already_paid_through_a_payslip = False
            ctx = wizard.env.context
            if ctx.get("active_model") != "account.move":
                continue
            move_ids = ctx.get("active_ids") or []
            if not move_ids and ctx.get("active_id"):
                move_ids = [ctx["active_id"]]
            if not move_ids:
                continue
            moves = self.env["account.move"].browse(move_ids).exists()
            if moves.mapped("payslip_ids"):
                wizard.is_already_paid_through_a_payslip = True
