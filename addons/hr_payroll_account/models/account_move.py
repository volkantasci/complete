# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models


class AccountMovePayslip(models.Model):
    _inherit = "account.move"

    payslip_ids = (
        fields.One2many(
            comodel_name="hr.payslip",
            inverse_name="move_id",
            string="Payslips",
        )
    )
    payslip_count = (
        fields.Integer(
            string="Payslips Count",
            compute="_compute_payslip_count",
        )
    )

    @api.depends("payslip_ids")
    def _compute_payslip_count(
        self,
    ):
        for entry in self:
            entry.payslip_count = len(entry.payslip_ids)

    def action_open_payslip(
        self,
    ):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Payslips"),
            "res_model": "hr.payslip",
            "view_mode": "list,form",
            "domain": [("move_id", "=", self.id)],
            "context": {"create": False},
        }
