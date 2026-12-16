# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class HrSalaryRuleAccount(models.Model):
    _name = "hr.salary.rule"
    _inherit = ["hr.salary.rule", "analytic.mixin"]

    account_debit = (
        fields.Many2one(
            comodel_name="account.account",
            string="Debit Account",
            company_dependent=True,
            help="Ledger account debited by positive rule amounts; a "
            "negative amount credits it instead.",
        )
    )
    account_credit = (
        fields.Many2one(
            comodel_name="account.account",
            string="Credit Account",
            company_dependent=True,
            help="Ledger account credited by positive rule amounts; a "
            "negative amount debits it instead.",
        )
    )
    not_computed_in_net = (
        fields.Boolean(
            string="Excluded from Net",
            help="Keep this rule out of the payslip net salary total. It "
            "is still evaluated and shown in reports.",
        )
    )
    debit_tag_ids = (
        fields.Many2many(
            comodel_name="account.account.tag",
            relation="hr_salary_rule_debit_account_tag_rel",
            column1="salary_rule_id",
            column2="tag_id",
            string="Debit Tags",
            help="Account tags attached to debit journal lines of this rule.",
        )
    )
    credit_tag_ids = (
        fields.Many2many(
            comodel_name="account.account.tag",
            relation="hr_salary_rule_credit_account_tag_rel",
            column1="salary_rule_id",
            column2="tag_id",
            string="Credit Tags",
            help="Account tags attached to credit journal lines of this rule.",
        )
    )
    split_move_lines = (
        fields.Boolean(
            string="Split on Names",
            help="In batch payroll entries, keep one journal item per line "
            "label rather than merging equal buckets.",
        )
    )
    employee_move_line = (
        fields.Boolean(
            string="Set Employee on Account Line",
            help="Put the employee partner on account lines of this rule "
            "so batch entries stay split per employee.",
        )
    )
    batch_payroll_move_lines = (
        fields.Boolean(
            string="Batch Payroll Journal Items",
            compute="_compute_batch_payroll_move_lines",
            help="Whether the active company posts one consolidated payroll "
            "entry per pay run instead of one per payslip.",
        )
    )

    @api.depends_context("company")
    def _compute_batch_payroll_move_lines(
        self,
    ):
        consolidated = bool(self.env.company.batch_payroll_move_lines)
        for rule in self:
            rule.batch_payroll_move_lines = consolidated
