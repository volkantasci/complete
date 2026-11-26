# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Hooks of the valuation on entries, journal items and their matching."""
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError


def tr_internal(env, key):
    """A context key set by this module's own code, which runs it as superuser; a client may
    send any context key, but cannot reach the superuser."""
    return env.su and env.context.get(key)


def tr_plan_line_ids(plan):
    """The ids of all the journal items of a Community reconciliation plan (recordsets or
    nested lists), collected in one pass."""
    ids = []
    stack = [plan]
    while stack:
        node = stack.pop()
        if isinstance(node, models.BaseModel):
            ids.extend(node._ids)
        else:
            stack.extend(node)
    return ids


class AccountMove(models.Model):
    _inherit = 'account.move'

    tr_revaluation_id = fields.Many2one(
        'complete.tr.revaluation', string='Currency valuation', copy=False, readonly=True,
        index='btree_not_null', ondelete='restrict')
    tr_reval_kind = fields.Selection(
        [('valuation', 'Valuation'), ('correction', 'Settled since the valuation'),
         ('reversal', 'Reversal')], string='Valuation entry kind', copy=False, readonly=True)
    tr_reval_partial_id = fields.Many2one(
        'account.partial.reconcile', string='Settlement corrected', copy=False, readonly=True,
        index='btree_not_null', ondelete='set null')
    tr_reval_at_posting = fields.Boolean(string='Corrected at posting', copy=False,
                                         readonly=True)

    def _tr_draft_runs(self):
        """The draft runs whose valuation entry is among these draft entries."""
        drafts = self.filtered(lambda m: m.state == 'draft' and m.tr_revaluation_id)
        return drafts.tr_revaluation_id.sudo().filtered(
            lambda r: r.state == 'draft' and r.move_id in drafts)

    def _post(self, soft=True):
        runs = self._tr_draft_runs()
        runs._tr_check_before_post()
        posted = super()._post(soft=soft)
        runs.filtered(lambda r: r.move_id.state == 'posted')._tr_after_post()
        return posted

    def button_draft(self):
        for move in self:
            if move.tr_revaluation_id and move.state == 'posted':
                raise UserError(self.env._(
                    'An entry of a posted currency valuation is not reset to draft: reverse '
                    'the valuation run instead.'))
        shares = self.env['complete.tr.revaluation.share'].sudo().search([
            ('item_line_id', 'in', self.line_ids.ids), ('run_id.state', '=', 'posted')],
            limit=1)
        if shares:
            raise UserError(self.env._(
                'This entry is valued by the currency valuation "%s": reverse that valuation '
                'before resetting the entry to draft.', shares.run_id.name))
        return super().button_draft()

    def _reverse_moves(self, default_values_list=None, cancel=False):
        tracked = self.filtered('tr_revaluation_id')
        if not tracked:
            return super()._reverse_moves(default_values_list=default_values_list, cancel=cancel)
        if not tr_internal(self.env, 'tr_reval_internal'):
            corrections = tracked.filtered(lambda m: m.tr_reval_kind == 'correction')
            if corrections:
                raise UserError(self.env._(
                    'An entry that corrects a valuation for a settlement is reversed by '
                    'undoing that reconciliation.'))
        runs = tracked.tr_revaluation_id.sudo().filtered(lambda r: r.move_id in self)
        if not runs:
            return super()._reverse_moves(default_values_list=default_values_list, cancel=cancel)
        default_values_list = list(default_values_list or [{} for _move in self])
        moves = self
        for run in runs:
            run._tr_check_reversible()
            # the corrections made at posting go with the valuation they belong to
            for correction in run._tr_posting_corrections() - moves:
                moves |= correction
                default_values_list.append({
                    'date': max(correction.date, run.reversal_date or run.date),
                    'ref': self.env._('Reversal of %s', correction.ref or correction.name)})
        reversals = super(AccountMove, moves.sudo().with_context(
            tr_reval_reversing=True, tr_reval_internal=True))._reverse_moves(
            default_values_list=default_values_list, cancel=True)
        for run in runs:
            mine = reversals.filtered(lambda m, run=run: m.reversed_entry_id.tr_revaluation_id
                                      == run)
            run._tr_after_reverse(moves, mine)
        return reversals.with_env(self.env)


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    tr_reval_line_id = fields.Many2one('complete.tr.revaluation.line', copy=False,
                                       string='Currency valuation line',
                                       readonly=True, index='btree_not_null',
                                       ondelete='set null')
    tr_reval_side = fields.Selection(
        [('debit', 'Debit difference'), ('credit', 'Credit difference')],
        string='Valuation side', copy=False, readonly=True)
    tr_reval_share_ids = fields.One2many('complete.tr.revaluation.share', 'move_line_id',
                                         string='Valuation shares')

    @api.model
    def _reconcile_plan(self, reconciliation_plan):
        state = None
        if not tr_internal(self.env, 'tr_reval_reversing'):
            ids = tr_plan_line_ids(reconciliation_plan)
            if ids:
                state = self.env['complete.tr.revaluation.share']._tr_before_reconcile(
                    self.browse(ids))
        result = super()._reconcile_plan(reconciliation_plan)
        if state:
            self.env['complete.tr.revaluation.share']._tr_after_reconcile(state)
        return result


class AccountPartialReconcile(models.Model):
    _inherit = 'account.partial.reconcile'

    tr_reval_share_id = fields.Many2one('complete.tr.revaluation.share', index='btree_not_null',
                                        string='Valuation share',
                                        ondelete='set null', readonly=True)
    tr_reval_kind = fields.Selection(
        [('item', 'Valuation of the item'), ('consume', 'Valuation taken back')],
        string='Valuation matching', readonly=True)

    def unlink(self):
        partials = self.sudo()
        reversing = tr_internal(self.env, 'tr_reval_reversing')
        # a settlement undone: its corrections are reversed, giving the shares back
        corrections = self.env['account.move'].sudo().search([
            ('tr_reval_partial_id', 'in', self.ids), ('tr_reval_kind', '=', 'correction'),
            ('state', '=', 'posted'), ('reversal_move_ids', '=', False)])
        given_back = []
        kept = []
        for partial in partials.filtered('tr_reval_share_id'):
            share = partial.tr_reval_share_id
            if share.run_id.state != 'posted':
                continue
            if partial.tr_reval_kind == 'consume':
                given_back.append((share, partial.amount))
            elif partial.tr_reval_kind == 'item' and not reversing:
                # undoing a payment's matching of the item does not undo its valuation
                kept.append((share, partial.debit_move_id, partial.credit_move_id,
                             partial.amount))
        result = super().unlink()
        Share = self.env['complete.tr.revaluation.share'].sudo()
        currency_of = lambda share: share.company_id.currency_id  # noqa: E731
        for share, amount in given_back:
            if not share.exists():
                continue
            if share.side == 'increase':
                share.amount_open = currency_of(share).round(share.amount_open + amount)
            elif not reversing and share.item_line_id.parent_state == 'posted':
                # the part of a lowering share taken back by a settlement goes to the item again
                Share._tr_match(share.move_line_id, share.item_line_id, amount, share, 'item')
        for share, debit, credit, amount in kept:
            if share.exists() and debit.exists() and credit.exists() \
                    and debit.parent_state == 'posted' and credit.parent_state == 'posted':
                Share._tr_match(debit, credit, amount, share, 'item')
        for correction in corrections.exists():
            # dated as the Community dates the reversal of its exchange difference: in the
            # correction's period, or just after a lock date
            date = correction.date
            if lock_dates := correction._get_violated_lock_dates(
                    date, correction._affect_tax_report()):
                date = lock_dates[-1][0] + timedelta(days=1)
            reversal = correction.sudo().with_context(tr_reval_internal=True)._reverse_moves(
                [{'date': date,
                  'ref': self.env._('Reversal of %s', correction.ref or correction.name)}],
                cancel=True)
            reversal.write({'tr_revaluation_id': correction.tr_revaluation_id.id,
                            'tr_reval_kind': 'reversal'})
        return result
