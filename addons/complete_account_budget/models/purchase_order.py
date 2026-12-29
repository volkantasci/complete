# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    budget_commitment = fields.Monetary(
        compute='_compute_budget',
        string='Budget Commitment',
        currency_field='company_currency_id',
        help='Signed sum of confirmed order line commitments in matching analytic budgets '
             '(follows each budget line planned direction, company currency).',
    )
    is_above_budget = fields.Boolean(
        compute='_compute_budget',
        string='Above Budget',
    )
    has_budget = fields.Boolean(compute='_compute_budget', string='In Budget')

    @api.depends(
        'order_line.budget_commitment',
        'order_line.is_above_budget',
        'order_line.analytic_distribution',
        'state',
        'date_approve',
    )
    def _compute_budget(self):
        for order in self:
            lines = order.order_line.filtered(lambda line: not line.display_type)
            lines.invalidate_recordset(['budget_commitment', 'is_above_budget'])
            order.budget_commitment = order.company_currency_id.round(
                sum(lines.mapped('budget_commitment'))
            )
            order.is_above_budget = any(lines.mapped('is_above_budget'))
            order.has_budget = any(
                line._matching_budget_lines()
                for line in order.order_line
                if not line.display_type
            )

    def action_open_budget_report(self):
        self.ensure_one()
        accounts = self.env['account.analytic.account']
        for line in self.order_line:
            accounts |= line._get_budget_analytic_accounts()
        action = self.env['ir.actions.act_window']._for_xml_id(
            'complete_account_budget.action_account_budget_report'
        )
        action['domain'] = [('analytic_account_id', 'in', accounts.ids)]
        action['context'] = {}
        return action