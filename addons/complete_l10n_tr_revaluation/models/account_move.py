# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Hooks of the valuation on entries, journal items and their matching."""
from odoo import api, fields, models
from odoo.exceptions import UserError


def tr_flatten_plan(plan, model):
    """All the journal items of a Community reconciliation plan (recordsets or nested lists)."""
    lines = model.browse()
    for node in plan:
        if isinstance(node, models.BaseModel):
            lines |= node
        else:
            lines |= tr_flatten_plan(node, model)
    return lines


class AccountMove(models.Model):
    _inherit = 'account.move'

    tr_revaluation_id = fields.Many2one(
        'complete.tr.revaluation', string='Currency valuation', copy=False, readonly=True,
        index='btree_not_null', ondelete='restrict')

    def _post(self, soft=True):
        runs = self.filtered(lambda m: m.state == 'draft').tr_revaluation_id.sudo()
        runs._tr_check_before_post()
        posted = super()._post(soft=soft)
        runs.filtered(lambda r: r.move_id.state == 'posted')._tr_after_post()
        return posted

    def button_draft(self):
        for move in self:
            if move.tr_revaluation_id and move.state == 'posted':
                raise UserError(self.env._(
                    'The entry of a posted currency valuation is not reset to draft: reverse '
                    'the valuation run instead.'))
        shares = self.env['complete.tr.revaluation.share'].sudo().search([
            ('item_line_id', 'in', self.line_ids.ids), ('run_id.state', '=', 'posted')])
        if shares:
            raise UserError(self.env._(
                'This entry is valued by the currency valuation "%s": reverse that valuation '
                'before resetting the entry to draft.', shares[:1].run_id.name))
        return super().button_draft()

    def _reverse_moves(self, default_values_list=None, cancel=False):
        runs = self.tr_revaluation_id.sudo()
        if not runs:
            return super()._reverse_moves(default_values_list=default_values_list, cancel=cancel)
        for run in runs:
            run._tr_check_reversible()
        reversals = super(AccountMove, self.with_context(tr_reval_reversing=True))._reverse_moves(
            default_values_list=default_values_list, cancel=True)
        for move, reversal in zip(self, reversals, strict=True):
            if move.tr_revaluation_id:
                move.tr_revaluation_id.sudo()._tr_after_reverse(reversal)
        return reversals.with_env(self.env)


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    tr_reval_line_id = fields.Many2one('complete.tr.revaluation.line', copy=False,
                                       string='Currency valuation line',
                                       readonly=True, index='btree_not_null',
                                       ondelete='set null')
    tr_reval_side = fields.Selection(
        [('increase', 'Raises open items'), ('decrease', 'Lowers open items'),
         ('plain', 'Balance')], string='Valuation side', copy=False, readonly=True)
    tr_reval_share_ids = fields.One2many('complete.tr.revaluation.share', 'move_line_id',
                                         string='Valuation shares')

    @api.model
    def _reconcile_plan(self, reconciliation_plan):
        context = self.env.context
        if not (context.get('move_reverse_cancel') or context.get('no_exchange_difference')
                or context.get('tr_reval_reversing')):
            lines = tr_flatten_plan(reconciliation_plan, self.env['account.move.line'])
            if lines:
                self.env['complete.tr.revaluation.share']._tr_consume(lines)
        return super()._reconcile_plan(reconciliation_plan)


class AccountPartialReconcile(models.Model):
    _inherit = 'account.partial.reconcile'

    tr_reval_share_id = fields.Many2one('complete.tr.revaluation.share', index='btree_not_null',
                                        string='Valuation share',
                                        ondelete='set null', readonly=True)

    def unlink(self):
        # a partial that used up an open share (a payment matched later) gives it back when it
        # is undone, so the item is valued again at the next payment
        give_back = [(partial.tr_reval_share_id, partial.amount) for partial in self.sudo()
                     if partial.tr_reval_share_id.side == 'increase'
                     and partial.tr_reval_share_id.run_id.state == 'posted']
        # a partial that lowered an open item stays: undoing a payment's matching of the item
        # does not undo its valuation (the run is reversed for that)
        keep = [] if self.env.context.get('tr_reval_reversing') else [
            (partial.tr_reval_share_id, partial.debit_move_id, partial.credit_move_id,
             partial.amount) for partial in self.sudo()
            if partial.tr_reval_share_id.side == 'decrease'
            and partial.tr_reval_share_id.run_id.state == 'posted']
        result = super().unlink()
        for share, amount in give_back:
            if share.exists():
                share.amount_open = share.company_id.currency_id.round(
                    share.amount_open + amount)
        Share = self.env['complete.tr.revaluation.share']
        for share, debit, credit, amount in keep:
            if share.exists() and debit.exists() and credit.exists() \
                    and debit.parent_state == 'posted' and credit.parent_state == 'posted':
                Share._tr_match(debit, credit, amount, share)
        return result
