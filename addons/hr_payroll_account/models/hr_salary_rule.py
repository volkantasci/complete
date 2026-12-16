# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class HrSalaryRuleAccount(models.Model):
    _inherit = "hr.salary.rule"

    account_debit = fields.Many2one(
        comodel_name="account.account",
        string="Debit Account",
        company_dependent=True,
        help="Account this rule posts to in journal entries. Positive "
        "amounts debit the account, negative amounts credit it.",
    )
    account_credit = fields.Many2one(
        comodel_name="account.account",
        string="Credit Account",
        company_dependent=True,
        help="Account this rule posts to in journal entries. Positive "
        "amounts credit the account, negative amounts debit it.",
    )
    not_computed_in_net = fields.Boolean(
        string="Excluded from Net",
        help="Keep this rule out of the net salary of the payslip. The "
        "rule is still computed and reported, but it does not affect "
        "the net pay.",
    )
    debit_tag_ids = fields.Many2many(
        comodel_name="account.account.tag",
        relation="hr_salary_rule_debit_account_tag_rel",
        column1="salary_rule_id",
        column2="tag_id",
        string="Debit Tags",
        help="Account tags applied to the debit lines of this rule.",
    )
    credit_tag_ids = fields.Many2many(
        comodel_name="account.account.tag",
        relation="hr_salary_rule_credit_account_tag_rel",
        column1="salary_rule_id",
        column2="tag_id",
        string="Credit Tags",
        help="Account tags applied to the credit lines of this rule.",
    )
    split_move_lines = fields.Boolean(
        string="Split on Names",
        help="When batch payroll journal entries are enabled, keep one "
        "journal item per line label instead of merging identical "
        "buckets into a single line.",
    )
    employee_move_line = fields.Boolean(
        string="Set Employee on Account Line",
        help="Put the employee on the account lines of this rule so each "
        "employee keeps a separate journal item in batch entries.",
    )
    batch_payroll_move_lines = fields.Boolean(
        string="Batch Payroll Journal Items",
        compute="_compute_batch_payroll_move_lines",
        help="Whether the company consolidates payroll journal entries "
        "per pay run instead of posting one entry per payslip.",
    )
    analytic_distribution = fields.Json(
        string="Analytic Distribution",
        groups="hr.group_hr_user",
        widget="analytic_distribution",
        help="Analytic distribution applied to the journal entry lines "
        "generated from this salary rule.",
    )

    @api.depends("company_id")
    def _compute_batch_payroll_move_lines(self):
        batch = bool(self.env.company.batch_payroll_move_lines)
        for rule in self:
            rule.batch_payroll_move_lines = batch
