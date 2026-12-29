# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class PurchaseOrderLine(models.Model):
    _inherit = 'purchase.order.line'

    budget_currency_id = fields.Many2one(
        related='order_id.company_currency_id', string='Budget Currency', readonly=True,
    )
    budget_commitment = fields.Monetary(
        compute='_compute_budget_commitment',
        string='Budget Commitment',
        currency_field='budget_currency_id',
        help='Signed amount of this line counted as committed in matching analytic budgets '
             '(follows each budget line planned direction, company currency).',
    )
    is_above_budget = fields.Boolean(
        compute='_compute_budget_commitment',
        string='Above Budget',
        help='A matching analytic budget line already exceeds its planned amount.',
    )

    def _get_budget_analytic_accounts(self):
        self.ensure_one()
        accounts = self.env['account.analytic.account']
        for key in (self.analytic_distribution or {}):
            ids = [int(part) for part in str(key).split(',') if str(part).strip().isdigit()]
            accounts |= self.env['account.analytic.account'].browse(ids)
        return accounts.exists()

    def _get_budget_reference_date(self):
        self.ensure_one()
        return fields.Date.to_date(
            self.order_id.date_approve or self.order_id.date_order
        )

    def _matching_budget_lines(self):
        self.ensure_one()
        if self.display_type or self.order_id.state != 'purchase':
            return self.env['complete.account.budget.line']
        accounts = self._get_budget_analytic_accounts()
        if not accounts:
            return self.env['complete.account.budget.line']
        order_date = self._get_budget_reference_date()
        if not order_date:
            return self.env['complete.account.budget.line']
        budgets = self.env['complete.account.budget'].sudo().search([
            ('company_id', '=', self.company_id.id),
            ('state', 'in', ('open', 'done', 'revised')),
            ('date_from', '<=', order_date),
            ('date_to', '>=', order_date),
        ])
        return budgets.line_ids.filtered(
            lambda line: line.analytic_account_id in accounts
        ).sudo()

    @api.depends(
        'analytic_distribution',
        'price_subtotal',
        'currency_id',
        'company_id',
        'order_id.state',
        'order_id.date_approve',
        'order_id.date_order',
    )
    def _compute_budget_commitment(self):
        for line in self:
            commitment = 0.0
            above = False
            matching = line._matching_budget_lines()
            matching.invalidate_recordset()
            for budget_line in matching:
                budget = budget_line.budget_id
                commitment += budget_line._po_line_committed_amount(
                    line,
                    {budget_line.analytic_account_id.id},
                    budget,
                    planned_amount=budget_line.planned_amount,
                )
            if any(budget_line.is_above_budget for budget_line in matching):
                above = True
            line.budget_commitment = line.budget_currency_id.round(commitment)
            line.is_above_budget = above