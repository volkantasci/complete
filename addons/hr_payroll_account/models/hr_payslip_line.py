# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class HrPayslipLineAccount(models.Model):
    _inherit = "hr.payslip.line"

    debit_tag_ids = (
        fields.Many2many(
            related="salary_rule_id.debit_tag_ids",
            string="Debit Tags",
        )
    )
    credit_tag_ids = (
        fields.Many2many(
            related="salary_rule_id.credit_tag_ids",
            string="Credit Tags",
        )
    )
    salary_rule_account_debit = (
        fields.Many2one(
            related="salary_rule_id.account_debit",
            string="Debit Account",
        )
    )
    salary_rule_account_credit = (
        fields.Many2one(
            related="salary_rule_id.account_credit",
            string="Credit Account",
        )
    )
