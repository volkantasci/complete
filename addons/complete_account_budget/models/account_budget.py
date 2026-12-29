# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools.float_utils import float_compare


class AccountBudget(models.Model):
    _name = 'complete.account.budget'
    _description = 'Analytic Budget'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date_from desc, id desc'
    _check_company_auto = True

    name = fields.Char(required=True, tracking=True)
    reference = fields.Char(tracking=True)
    plan_id = fields.Many2one(
        'account.analytic.plan',
        string='Analytic Plan',
        required=True,
        tracking=True,
        domain="[('parent_id', '=', False)]",
    )
    analytic_account_ids = fields.Many2many(
        'account.analytic.account',
        string='Analytic Accounts',
        compute='_compute_analytic_account_ids',
        store=True,
        readonly=False,
        help='Empty means all analytic accounts of the plan for the budget company.',
    )
    line_ids = fields.One2many(
        'complete.account.budget.line', 'budget_id', string='Budget Lines', copy=True
    )
    company_id = fields.Many2one(
        'res.company', required=True, default=lambda self: self.env.company, index=True,
    )
    currency_id = fields.Many2one(
        related='company_id.currency_id', string='Currency', readonly=True,
    )
    date_from = fields.Date(required=True, tracking=True)
    date_to = fields.Date(required=True, tracking=True)
    state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('open', 'Open'),
            ('revised', 'Revised'),
            ('done', 'Done'),
            ('cancel', 'Cancelled'),
        ],
        string='Status',
        default='draft',
        required=True,
        tracking=True,
        copy=False,
    )
    revision_of_id = fields.Many2one(
        'complete.account.budget', string='Revised From', readonly=True, copy=False, index=True,
    )
    revised_budget_ids = fields.One2many(
        'complete.account.budget', 'revision_of_id', string='Revisions', readonly=True,
    )
    revision_count = fields.Integer(compute='_compute_revision_count')
    note = fields.Text()
    planned_amount = fields.Monetary(compute='_compute_amounts', string='Planned')
    achieved_amount = fields.Monetary(string='Achieved', compute='_compute_amounts')
    committed_amount = fields.Monetary(string='Committed', compute='_compute_amounts')
    total_amount = fields.Monetary(
        string='Achieved + Committed', compute='_compute_amounts'
    )
    variance_amount = fields.Monetary(
        string='Variance (Planned - Achieved - Committed)', compute='_compute_amounts'
    )
    is_above_budget = fields.Boolean(string='Above Budget', compute='_compute_amounts')
    line_count = fields.Integer(compute='_compute_line_count')

    @api.depends('plan_id', 'company_id')
    def _compute_analytic_account_ids(self):
        Account = self.env['account.analytic.account']
        for budget in self:
            if not budget.plan_id:
                budget.analytic_account_ids = Account
                continue
            accounts = Account.search([
                ('plan_id', 'child_of', budget.plan_id.id),
                '|', ('company_id', '=', False), ('company_id', '=', budget.company_id.id),
            ])
            budget.analytic_account_ids = budget.analytic_account_ids & accounts

    def _compute_revision_count(self):
        for budget in self:
            budget.revision_count = len(budget.revised_budget_ids)

    @api.depends(
        'line_ids',
        'line_ids.planned_amount',
        'line_ids.analytic_account_id',
        'state',
        'date_from',
        'date_to',
        'company_id',
    )
    def _compute_amounts(self):
        for budget in self:
            lines = budget.line_ids
            currency = budget.currency_id or budget.company_id.currency_id
            planned = sum(lines.mapped('planned_amount'))
            achieved = lines._get_achieved_amount()
            committed = lines._get_committed_amount()
            budget.planned_amount = currency.round(planned)
            budget.achieved_amount = currency.round(achieved)
            budget.committed_amount = currency.round(committed)
            total = budget.achieved_amount + budget.committed_amount
            budget.total_amount = currency.round(total)
            budget.variance_amount = currency.round(budget.planned_amount - total)
            budget.is_above_budget = budget._is_over_budget(
                budget.planned_amount, total, currency.decimal_places or 2
            )

    def _is_over_budget(self, planned, total, precision=2):
        """True when the actual total exceeds the planned amount in the planned direction."""
        comparison = float_compare(total, planned, precision_digits=precision)
        if planned > 0:
            return comparison > 0
        if planned < 0:
            return comparison < 0
        return comparison != 0

    def _compute_line_count(self):
        for budget in self:
            budget.line_count = len(budget.line_ids)

    @api.constrains('date_from', 'date_to')
    def _check_dates(self):
        for budget in self:
            if budget.date_from and budget.date_to and budget.date_from > budget.date_to:
                raise ValidationError(
                    self.env._('The budget end date must be after its start date.')
                )

    @api.constrains('line_ids', 'line_ids.analytic_account_id')
    def _check_unique_analytic_accounts(self):
        for budget in self:
            accounts = budget.line_ids.mapped('analytic_account_id')
            if len(accounts) != len(set(accounts.ids)):
                raise ValidationError(
                    self.env._('Each analytic account can appear only once in a budget.')
                )

    def _set_state(self, state):
        return super().write({'state': state})

    def write(self, vals):
        if 'state' in vals:
            raise UserError(self.env._('Change the budget status with its workflow buttons.'))
        protected = (
            'name', 'reference', 'plan_id', 'analytic_account_ids', 'company_id',
            'date_from', 'date_to', 'line_ids',
        )
        if any(field in vals for field in protected):
            locked = self.filtered(lambda budget: budget.state in ('open', 'done'))
            if locked:
                raise UserError(
                    self.env._('Open or done budgets cannot be modified; revise them instead.')
                )
        return super().write(vals)

    def unlink(self):
        blocked = self.filtered(lambda budget: budget.state in ('open', 'done'))
        if blocked:
            raise UserError(self.env._('Budgets that are open or done cannot be deleted.'))
        return super().unlink()

    def action_open(self):
        for budget in self:
            if budget.state != 'draft':
                raise UserError(self.env._('Only draft budgets can be opened.'))
            if not budget.line_ids:
                raise UserError(self.env._('Add at least one budget line before opening.'))
        self._set_state('open')
        return True

    def action_revise(self):
        revised = self.browse()
        for budget in self:
            if budget.state not in ('open', 'done'):
                raise UserError(self.env._('Only open or done budgets can be revised.'))
            if budget.revised_budget_ids.filtered(lambda b: b.state != 'cancel'):
                raise UserError(
                    self.env._('This budget already has a revision; revise the latest one.')
                )
            revised |= self.create(budget._prepare_revision_vals())
        self._set_state('revised')
        return revised._open_revision_action() if len(revised) == 1 else True

    def _prepare_revision_vals(self):
        self.ensure_one()
        return {
            'name': self.env._('%s (revised)', self.name),
            'reference': self.reference,
            'plan_id': self.plan_id.id,
            'analytic_account_ids': [Command.set(self.analytic_account_ids.ids)],
            'company_id': self.company_id.id,
            'date_from': self.date_from,
            'date_to': self.date_to,
            'revision_of_id': self.id,
            'note': self.note,
            'line_ids': [Command.create({
                'analytic_account_id': line.analytic_account_id.id,
                'planned_amount': line.planned_amount,
                'note': line.note,
            }) for line in self.line_ids],
        }

    def _open_revision_action(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.name,
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_done(self):
        for budget in self:
            if budget.state != 'open':
                raise UserError(self.env._('Only open budgets can be closed.'))
        self._set_state('done')
        return True

    def action_cancel(self):
        for budget in self:
            if budget.state in ('done', 'cancel'):
                raise UserError(self.env._('Done budgets cannot be cancelled.'))
        self._set_state('cancel')
        return True

    def action_reset_draft(self):
        for budget in self:
            if budget.state != 'cancel':
                raise UserError(self.env._('Only cancelled budgets can be reset to draft.'))
        self._set_state('draft')
        return True

    def action_view_revisions(self):
        self.ensure_one()
        action = {
            'type': 'ir.actions.act_window',
            'name': self.env._('Budget Revisions'),
            'res_model': self._name,
            'view_mode': 'list,form',
            'domain': [('revision_of_id', '=', self.id)],
        }
        if self.revised_budget_ids:
            action.update({'view_mode': 'form', 'res_id': self.revised_budget_ids[0].id})
        return action


class AccountBudgetLine(models.Model):
    _name = 'complete.account.budget.line'
    _description = 'Analytic Budget Line'
    _order = 'analytic_account_id, id'
    _check_company_auto = True
    _rec_name = 'analytic_account_id'

    budget_id = fields.Many2one(
        'complete.account.budget', required=True, ondelete='cascade', index=True,
    )
    company_id = fields.Many2one(related='budget_id.company_id', store=True, index=True)
    currency_id = fields.Many2one(related='budget_id.currency_id', readonly=True)
    analytic_account_id = fields.Many2one(
        'account.analytic.account', required=True, ondelete='restrict', index=True,
    )
    analytic_plan_id = fields.Many2one(
        related='analytic_account_id.plan_id', store=True, readonly=True,
    )
    planned_amount = fields.Monetary(required=True, default=0.0)
    achieved_amount = fields.Monetary(compute='_compute_amounts', string='Achieved')
    committed_amount = fields.Monetary(compute='_compute_amounts', string='Committed')
    total_amount = fields.Monetary(compute='_compute_amounts', string='Achieved + Committed')
    variance_amount = fields.Monetary(compute='_compute_amounts')
    is_above_budget = fields.Boolean(compute='_compute_amounts')
    note = fields.Char()

    @api.depends(
        'planned_amount',
        'budget_id.state',
        'budget_id.date_from',
        'budget_id.date_to',
        'analytic_account_id',
    )
    def _compute_amounts(self):
        for line in self:
            currency = line.currency_id or line.company_id.currency_id
            achieved = line._get_achieved_amount()
            committed = line._get_committed_amount()
            line.achieved_amount = currency.round(achieved)
            line.committed_amount = currency.round(committed)
            total = line.achieved_amount + line.committed_amount
            line.total_amount = currency.round(total)
            line.variance_amount = currency.round(line.planned_amount - total)
            line.is_above_budget = line.budget_id._is_over_budget(
                line.planned_amount,
                total,
                currency.decimal_places or 2,
            )

    def _get_achieved_amount(self):
        """Sum posted analytic lines of these budget lines inside each budget period."""
        budgets = self.mapped('budget_id').filtered(
            lambda budget: budget.state in ('open', 'done', 'revised')
        )
        if not budgets or not self:
            return 0.0
        analytic_lines = self.env['account.analytic.line'].sudo().search([
            ('company_id', 'in', budgets.mapped('company_id').ids),
            ('date', '<=', max(budgets.mapped('date_to'))),
            ('date', '>=', min(budgets.mapped('date_from'))),
            '|',
            ('move_line_id', '=', False),
            ('move_line_id.parent_state', '=', 'posted'),
        ])
        by_account = {}
        for analytic_line in analytic_lines:
            for account in analytic_line._get_analytic_accounts():
                by_account.setdefault(account.id, []).append(analytic_line)
        total = 0.0
        for line in self:
            budget = line.budget_id
            if budget.state not in ('open', 'done', 'revised') or not line.analytic_account_id:
                continue
            for analytic_line in by_account.get(line.analytic_account_id.id, ()):
                if budget.date_from <= analytic_line.date <= budget.date_to:
                    total += analytic_line.amount
        return total

    def _get_committed_amount(self):
        """Sum confirmed purchase order lines of these budget lines inside each period."""
        budgets = self.mapped('budget_id').filtered(
            lambda budget: budget.state in ('open', 'done', 'revised')
        )
        if not budgets or not self:
            return 0.0
        orders = self.env['purchase.order'].sudo().search([
            ('company_id', 'in', budgets.mapped('company_id').ids),
            ('state', '=', 'purchase'),
        ])
        total = 0.0
        for line in self:
            budget = line.budget_id
            if budget.state not in ('open', 'done', 'revised') or not line.analytic_account_id:
                continue
            account_ids = {line.analytic_account_id.id}
            for order in orders:
                order_date = fields.Date.to_date(order.date_approve or order.date_order)
                if not (budget.date_from <= order_date <= budget.date_to):
                    continue
                for po_line in order.order_line:
                    total += line._po_line_committed_amount(
                        po_line, account_ids, budget, planned_amount=line.planned_amount
                    )
        return total

    def _po_line_committed_amount(self, po_line, account_ids, budget, planned_amount=None):
        if po_line.display_type or not po_line.analytic_distribution:
            return 0.0
        amount = po_line.price_subtotal
        if po_line.currency_id and po_line.currency_id != budget.currency_id:
            order_date = fields.Date.to_date(
                po_line.order_id.date_approve or po_line.order_id.date_order
            )
            amount = po_line.currency_id._convert(
                amount, budget.currency_id, budget.company_id, order_date
            )
        total = 0.0
        for key, percentage in po_line.analytic_distribution.items():
            if not isinstance(percentage, (int, float)) or not percentage:
                continue
            key_ids = {
                int(part) for part in str(key).split(',') if str(part).strip().isdigit()
            }
            if key_ids & account_ids:
                total += amount * percentage / 100.0
        if planned_amount is not None and planned_amount < 0:
            return -total
        return total

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            budget = self.env['complete.account.budget'].browse(vals.get('budget_id'))
            account = self.env['account.analytic.account'].browse(vals.get('analytic_account_id'))
            if budget.state in ('open', 'done'):
                raise UserError(
                    self.env._('Open or done budgets cannot be modified; revise them instead.')
                )
            plan_mismatch = (
                budget.plan_id
                and account.plan_id
                and account.plan_id.root_id != budget.plan_id.root_id
            )
            if plan_mismatch:
                raise ValidationError(
                    self.env._('The analytic account must belong to the budget analytic plan.')
                )
            if account.company_id and account.company_id != budget.company_id:
                raise ValidationError(
                    self.env._('The analytic account must belong to the budget company.')
                )
        return super().create(vals_list)

    @api.constrains('budget_id', 'analytic_account_id')
    def _check_unique_budget_account(self):
        for line in self:
            account = line.analytic_account_id
            duplicates = line.budget_id.line_ids.filtered(
                lambda other, account=account: other.analytic_account_id == account
            )
            if len(duplicates) > 1:
                raise ValidationError(
                    self.env._('Each analytic account can appear only once in a budget.')
                )

    def write(self, vals):
        if any(
            field in vals
            for field in ('budget_id', 'analytic_account_id', 'planned_amount', 'note')
        ):
            locked = self.filtered(lambda line: line.budget_id.state in ('open', 'done'))
            if locked:
                raise UserError(
                    self.env._('Open or done budgets cannot be modified; revise them instead.')
                )
        return super().write(vals)

    def unlink(self):
        locked = self.filtered(lambda line: line.budget_id.state in ('open', 'done'))
        if locked:
            raise UserError(
                self.env._('Open or done budgets cannot be modified; revise them instead.')
            )
        return super().unlink()