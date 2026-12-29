# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class AccountBudgetReport(models.Model):
    _name = 'complete.account.budget.report'
    _description = 'Analytic Budget Report'
    _order = 'date_from desc, budget_id, analytic_account_id'
    _check_company_auto = True

    budget_id = fields.Many2one('complete.account.budget', ondelete='cascade', index=True)
    plan_id = fields.Many2one('account.analytic.plan', string='Analytic Plan', index=True)
    analytic_account_id = fields.Many2one(
        'account.analytic.account', string='Analytic Account', index=True
    )
    company_id = fields.Many2one('res.company', index=True)
    currency_id = fields.Many2one(related='company_id.currency_id', readonly=True)
    date_from = fields.Date(string='Start Date')
    date_to = fields.Date(string='End Date')
    state = fields.Selection(
        [
            ('open', 'Open'),
            ('revised', 'Revised'),
            ('done', 'Done'),
        ],
        string='Budget Status',
    )
    planned_amount = fields.Monetary(string='Planned')
    achieved_amount = fields.Monetary(string='Achieved')
    committed_amount = fields.Monetary(string='Committed')
    total_amount = fields.Monetary(string='Achieved + Committed')
    variance_amount = fields.Monetary(
        string='Variance (Planned - Achieved - Committed)'
    )
    is_above_budget = fields.Boolean(string='Above Budget')

    def _build_vals(self, budgets):
        vals = []
        for budget in budgets:
            for line in budget.line_ids:
                vals.append({
                    'budget_id': budget.id,
                    'plan_id': budget.plan_id.id,
                    'analytic_account_id': line.analytic_account_id.id,
                    'company_id': budget.company_id.id,
                    'date_from': budget.date_from,
                    'date_to': budget.date_to,
                    'state': budget.state,
                    'planned_amount': line.planned_amount,
                    'achieved_amount': line.achieved_amount,
                    'committed_amount': line.committed_amount,
                    'total_amount': line.total_amount,
                    'variance_amount': line.variance_amount,
                    'is_above_budget': line.is_above_budget,
                })
        return vals

    @api.model
    def refresh_report(self, company_ids=None, budget_ids=None):
        """Rebuild stored report rows from currently open/revised/done budgets."""
        domain = [('state', 'in', ('open', 'revised', 'done'))]
        if company_ids:
            domain.append(('company_id', 'in', list(company_ids)))
        if budget_ids:
            domain.append(('id', 'in', list(budget_ids)))
        budgets = self.env['complete.account.budget'].search(domain)
        budgets.invalidate_recordset()
        budgets.mapped('line_ids').invalidate_recordset()
        stale = self.search(
            [('company_id', 'in', budgets.mapped('company_id').ids)] if company_ids else []
        )
        if budget_ids:
            stale = stale.filtered(lambda row: row.budget_id.id in budget_ids)
        stale.sudo().unlink()
        vals = self._build_vals(budgets)
        if vals:
            return self.sudo().create(vals)
        return self.browse()

    def action_refresh_report(self):
        self.env['complete.account.budget.report'].refresh_report(
            company_ids=self.env.companies.ids
        )
        return True

    @api.model
    def action_open_refreshed_report(self):
        self.refresh_report(company_ids=self.env.companies.ids)
        action = self.env['ir.actions.act_window']._for_xml_id(
            'complete_account_budget.action_account_budget_report'
        )
        return action