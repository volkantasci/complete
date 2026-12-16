# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class AccountPaymentRegisterPayslip(models.TransientModel):
    _inherit = "account.payment.register"

    is_already_paid_through_a_payslip = fields.Boolean(
        string="Already Paid Through a Payslip",
        compute="_compute_is_already_paid_through_a_payslip",
    )

    @api.depends("company_id")
    def _compute_is_already_paid_through_a_payslip(self):
        for wizard in self:
            wizard.is_already_paid_through_a_payslip = False
            context = wizard.env.context
            if context.get("active_model") != "account.move":
                continue
            active_ids = context.get("active_ids") or []
            if not active_ids and context.get("active_id"):
                active_ids = [context["active_id"]]
            if not active_ids:
                continue
            moves = self.env["account.move"].browse(active_ids).exists()
            if moves.mapped("payslip_ids"):
                wizard.is_already_paid_through_a_payslip = True
