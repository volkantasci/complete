# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""The valuation of foreign-currency balances at a period end (Kur Değerlemesi, VUK 280).

A run collects, at its date, every balance carried in a foreign currency on the valued accounts,
by account, partner and currency, values it at the TCMB buying rate and books the difference to
646 Kambiyo Kârları or 656 Kambiyo Zararları in a draft entry. On reconcilable accounts the
difference is split over the open items (shares) so that a later payment's exchange difference
is counted from the valued amount (see ``complete.tr.revaluation.share``).
"""
from collections import defaultdict

from odoo import Command, api, fields, models
from odoo.addons.complete_l10n_tr_rates.models.tcmb_bulletin import TR_RATE_KINDS
from odoo.exceptions import UserError
from odoo.tools import format_date

from .res_company import tr_split_prefixes


def tr_format_rate(rate):
    """32.0 -> '32.0000', 0.316512 -> '0.316512': four decimals at least, six at most."""
    text = f'{rate:.6f}'.rstrip('0')
    whole, _dot, decimals = text.partition('.')
    return f'{whole}.{decimals.ljust(4, "0")}'


class CompleteTrRevaluation(models.Model):
    _name = 'complete.tr.revaluation'
    _description = 'Currency valuation run (Türkiye)'
    _order = 'date desc, id desc'
    _check_company_auto = True

    name = fields.Char(compute='_compute_tr_name', store=True)
    date = fields.Date(
        string='Valuation date', required=True, default=fields.Date.context_today,
        help='The balances open at the end of this day are valued at the TCMB buying rate of '
             'the latest bulletin dated on or before it; the entry is dated on it.')
    company_id = fields.Many2one('res.company', required=True, readonly=True,
                                 default=lambda self: self.env.company)
    currency_id = fields.Many2one(related='company_id.currency_id', string='Company currency')
    journal_id = fields.Many2one(
        'account.journal', string='Journal', check_company=True,
        domain="[('type', '=', 'general')]",
        default=lambda self: self.env.company.currency_exchange_journal_id,
        help='The journal of the valuation entry; the company\'s exchange difference journal by '
             'default.')
    state = fields.Selection(
        [('draft', 'Draft'), ('posted', 'Posted'), ('reversed', 'Reversed')],
        default='draft', required=True, readonly=True, copy=False)
    line_ids = fields.One2many('complete.tr.revaluation.line', 'run_id', string='Lines',
                               copy=False)
    move_id = fields.Many2one('account.move', string='Entry', readonly=True, copy=False,
                              check_company=True, index='btree_not_null')
    move_state = fields.Selection(related='move_id.state', string='Entry status')
    reversal_date = fields.Date(
        copy=False, help='Date of the reversing entry; the valuation date when empty.')
    reversal_move_id = fields.Many2one('account.move', string='Reversal', readonly=True,
                                       copy=False, check_company=True)
    total_gain = fields.Monetary(compute='_compute_tr_totals', currency_field='currency_id',
                                 string='Gains (646)')
    total_loss = fields.Monetary(compute='_compute_tr_totals', currency_field='currency_id',
                                 string='Losses (656)')

    @api.depends('date')
    def _compute_tr_name(self):
        for run in self:
            run.name = self.env._('Currency valuation %s', format_date(self.env, run.date)) \
                if run.date else self.env._('Currency valuation')

    @api.depends('line_ids.difference')
    def _compute_tr_totals(self):
        for run in self:
            differences = run.line_ids.mapped('difference')
            run.total_gain = sum(d for d in differences if d > 0)
            run.total_loss = -sum(d for d in differences if d < 0)

    @api.ondelete(at_uninstall=False)
    def _unlink_tr_only_drafts(self):
        for run in self:
            if run.state != 'draft' or (run.move_id and run.move_id.state == 'posted'):
                raise UserError(self.env._(
                    'Only a draft valuation run is deleted; reverse a posted one.'))
        self.move_id.filtered(lambda m: m.state == 'draft').unlink()

    # -- collecting the balances ------------------------------------------------------------

    def _tr_valued_accounts(self):
        """The company's accounts whose code starts with a valued prefix."""
        self.ensure_one()
        company = self.company_id
        prefixes = tuple(tr_split_prefixes(company.tr_reval_prefixes))
        if not prefixes:
            return self.env['account.account']
        accounts = self.env['account.account'].with_company(company).search(
            [('company_ids', 'parent_of', company.id)])
        return accounts.filtered(lambda a: a.code and a.code.startswith(prefixes))

    def _tr_rate_kind_of(self, account):
        cash = tuple(tr_split_prefixes(self.company_id.tr_reval_cash_prefixes))
        code = account.with_company(self.company_id).code or ''
        return 'banknote_buying' if cash and code.startswith(cash) else 'forex_buying'

    def _tr_line_domain(self, accounts):
        return [('company_id', '=', self.company_id.id), ('parent_state', '=', 'posted'),
                ('date', '<=', self.date), ('account_id', 'in', accounts.ids),
                ('currency_id', '!=', self.company_id.currency_id.id)]

    def _tr_collect(self):
        """{(account, partner, currency): {'amount_currency', 'book', 'reconcile', 'items'}}.

        Accounts that are not reconcilable: the posted lines up to the date. Reconcilable
        accounts: the open amounts of those lines; ``items`` are the lines open in currency."""
        self.ensure_one()
        accounts = self._tr_valued_accounts()
        Line = self.env['account.move.line'].with_company(self.company_id)
        collected = {}
        plain = accounts.filtered(lambda a: not a.reconcile)
        if plain:
            groups = Line._read_group(
                self._tr_line_domain(plain), ['account_id', 'partner_id', 'currency_id'],
                ['balance:sum', 'amount_currency:sum'])
            for account, partner, currency, balance, amount_currency in groups:
                collected[(account, partner, currency)] = {
                    'amount_currency': currency.round(amount_currency),
                    'book': self.currency_id.round(balance), 'reconcile': False,
                    'items': Line.browse()}
        matched = accounts - plain
        if matched:
            lines = Line.search(self._tr_line_domain(matched) + [('reconciled', '=', False)],
                                order='date, id')
            for line in lines:
                key = (line.account_id, line.partner_id, line.currency_id)
                data = collected.setdefault(key, {
                    'amount_currency': 0.0, 'book': 0.0, 'reconcile': True,
                    'items': Line.browse()})
                data['amount_currency'] += line.amount_residual_currency
                data['book'] += line.amount_residual
                if not line.currency_id.is_zero(line.amount_residual_currency):
                    data['items'] |= line
            for (_account, _partner, currency), data in collected.items():
                if data['reconcile']:
                    data['amount_currency'] = currency.round(data['amount_currency'])
                    data['book'] = self.currency_id.round(data['book'])
        return collected

    def _tr_settled_after(self):
        """Open items of the valued reconcilable accounts dated on or before the date that are
        reconciled with an entry dated after it: their open amount at the date is not known
        from the residuals, and their payment's exchange difference is already booked."""
        self.ensure_one()
        accounts = self._tr_valued_accounts().filtered('reconcile')
        if not accounts:
            return self.env['account.move.line']
        partials = self.env['account.partial.reconcile'].search([
            ('company_id', '=', self.company_id.id), ('max_date', '>', self.date),
            '|', ('debit_move_id.account_id', 'in', accounts.ids),
            ('credit_move_id.account_id', 'in', accounts.ids)])
        company_currency = self.company_id.currency_id
        early = self.env['account.move.line']
        for partial in partials:
            pair = (partial.debit_move_id, partial.credit_move_id)
            for line, other in (pair, pair[::-1]):
                # the Community dates an exchange difference of a past payment at the end of
                # its month; that entry follows the payment and does not count
                if (line.date <= self.date < other.date
                        and line.currency_id != company_currency
                        and line.parent_state == 'posted' and line.account_id in accounts
                        and not other.move_id.exchange_diff_partial_ids):
                    early |= line
        return early

    # -- splitting a reconcilable line over its open items ----------------------------------

    def _tr_open_increase(self, items):
        """{item: lira still open of earlier posted runs' shares that raise the item}."""
        shares = self.env['complete.tr.revaluation.share'].sudo().search([
            ('item_line_id', 'in', items.ids), ('side', '=', 'increase'),
            ('amount_open', '>', 0), ('run_id.state', '=', 'posted')])
        open_amounts = defaultdict(float)
        for share in shares:
            open_amounts[share.item_line_id] += share.amount_open
        return open_amounts

    def _tr_split(self, data, rate):
        """[(item or empty, difference)] over the open items of a reconcilable group, adding up
        to the group's difference; the rounding rest goes to the largest item."""
        currency = self.currency_id
        items = data['items']
        open_increase = self._tr_open_increase(items)
        parts = []
        for item in items:
            # an item's lira amount includes what earlier runs left open to raise it
            current = item.amount_residual + (open_increase.get(item, 0.0)
                                              if item.amount_residual_currency > 0
                                              else -open_increase.get(item, 0.0))
            target = currency.round(item.amount_residual_currency * rate)
            parts.append([item, currency.round(target - current)])
        total = currency.round(currency.round(data['amount_currency'] * rate) - data['book'])
        rest = currency.round(total - sum(d for _item, d in parts))
        if not currency.is_zero(rest):
            if parts:
                biggest = max(parts, key=lambda p: abs(p[0].amount_residual_currency))
                biggest[1] = currency.round(biggest[1] + rest)
            else:
                parts.append([items, rest])
        return [(item, d) for item, d in parts if not currency.is_zero(d)]

    # -- actions ------------------------------------------------------------------------------

    def _tr_check_draft(self):
        for run in self:
            if run.state != 'draft' or run.move_id:
                raise UserError(self.env._(
                    'The run "%s" has an entry: discard the draft entry first.', run.name))

    def _tr_refuse_settled(self):
        settled = self._tr_settled_after()
        if settled:
            names = ', '.join(sorted(set(settled.mapped('move_id.display_name')))[:10])
            raise UserError(self.env._(
                'These entries dated on or before %(date)s are reconciled with entries dated '
                'after it: %(names)s. Undo that reconciliation, post the valuation, then '
                'reconcile again, so that the exchange difference of the payment is counted '
                'from the valued amount.', date=format_date(self.env, self.date), names=names))

    def action_tr_compute(self):
        """Fill the lines: one per account, partner and currency with a difference."""
        Rate = self.env['l10n.tr.tcmb.rate']
        for run in self:
            run._tr_check_draft()
            run._tr_refuse_settled()
            run.line_ids.unlink()
            values = []
            for (account, partner, currency), data in run._tr_collect().items():
                kind = run._tr_rate_kind_of(account)
                rate = Rate._tr_lira_per_unit(currency, run.date, kind)
                revalued = run.currency_id.round(data['amount_currency'] * rate)
                difference = run.currency_id.round(revalued - data['book'])
                keep = (not rate or not run.currency_id.is_zero(difference)
                        or (data['reconcile'] and run._tr_split(data, rate)))
                if not keep:
                    continue
                values.append({
                    'run_id': run.id, 'account_id': account.id, 'partner_id': partner.id,
                    'currency_id': currency.id, 'amount_currency': data['amount_currency'],
                    'book_balance': data['book'], 'rate_kind': kind, 'rate': rate,
                    'reconcilable': data['reconcile']})
            self.env['complete.tr.revaluation.line'].create(values)
        return True

    def _tr_stale_lines(self):
        """Names of the groups whose balances changed since the lines were computed."""
        self.ensure_one()
        collected = self._tr_collect()
        stale = []
        known = set()
        for line in self.line_ids:
            key = (line.account_id, line.partner_id, line.currency_id)
            known.add(key)
            data = collected.get(key)
            if (not data or line.currency_id.compare_amounts(data['amount_currency'],
                                                             line.amount_currency)
                    or self.currency_id.compare_amounts(data['book'], line.book_balance)):
                stale.append(line.display_name)
        Rate = self.env['l10n.tr.tcmb.rate']
        for key, data in collected.items():
            if key in known:
                continue
            account, _partner, currency = key
            rate = Rate._tr_lira_per_unit(currency, self.date, self._tr_rate_kind_of(account))
            difference = self.currency_id.round(
                self.currency_id.round(data['amount_currency'] * rate) - data['book'])
            if not self.currency_id.is_zero(difference):
                stale.append(' / '.join(filter(None, (
                    account.display_name, key[1].display_name, currency.name))))
        return stale, collected

    def _tr_refuse_stale(self):
        stale, collected = self._tr_stale_lines()
        if stale:
            raise UserError(self.env._(
                'The balances changed since the run "%(run)s" was computed (%(lines)s). '
                'Discard the draft entry if any and compute again.',
                run=self.name, lines=', '.join(stale[:10])))
        return collected

    def action_tr_create_entry(self):
        """Make the draft entry of the run for review."""
        self.ensure_one()
        self._tr_check_draft()
        if not self.line_ids:
            raise UserError(self.env._('There is nothing to value: compute the run first.'))
        missing = self.line_ids.filtered(lambda line: line.rate <= 0)
        if missing:
            raise UserError(self.env._(
                'There is no rate for %s: enter the rate on the line (the TCMB bulletin of '
                'the date may be missing).', ', '.join(missing.mapped('display_name'))))
        self._tr_refuse_settled()
        collected = self._tr_refuse_stale()
        company = self.company_id
        journal = self.journal_id or company.currency_exchange_journal_id
        if not journal:
            raise UserError(self.env._(
                'Choose a journal for the valuation entry (the company has no exchange '
                'difference journal).'))
        gain_account = company.income_currency_exchange_account_id
        loss_account = company.expense_currency_exchange_account_id
        if not gain_account or not loss_account:
            raise UserError(self.env._(
                'Set the exchange gain and loss accounts (646 and 656) in the settings.'))
        commands = []
        shares = []
        counterparts = defaultdict(float)
        for line in self.line_ids:
            label = line._tr_label()
            sides = []
            if line.reconcilable:
                parts = self._tr_split(collected[line._tr_key()], line.rate)
                for side in ('increase', 'decrease'):
                    chosen = [(item, d) for item, d in parts
                              if line._tr_side_of(item, d) == side]
                    amount = self.currency_id.round(sum(d for _item, d in chosen))
                    if chosen and not self.currency_id.is_zero(amount):
                        sides.append((side, amount))
                        shares += [{
                            'run_line_id': line.id, 'item_line_id': item.id, 'side': side,
                            'amount': abs(d)} for item, d in chosen if item]
            elif not self.currency_id.is_zero(line.difference):
                sides.append(('plain', line.difference))
            for side, amount in sides:
                commands.append(Command.create({
                    'name': label, 'account_id': line.account_id.id,
                    'partner_id': line.partner_id.id, 'currency_id': line.currency_id.id,
                    'amount_currency': 0.0, 'balance': amount,
                    'tr_reval_line_id': line.id, 'tr_reval_side': side}))
                counterparts[(line.currency_id, line.rate_kind, line.rate, label)] -= amount
        for (currency, _kind, _rate, label), amount in counterparts.items():
            for part in (min(amount, 0.0), max(amount, 0.0)):
                if self.currency_id.is_zero(part):
                    continue
                commands.append(Command.create({
                    'name': label, 'account_id': (gain_account if part < 0 else loss_account).id,
                    'currency_id': currency.id, 'amount_currency': 0.0, 'balance': part}))
        if not commands:
            raise UserError(self.env._('There is no difference to book.'))
        move = self.env['account.move'].with_company(company).create({
            'move_type': 'entry', 'journal_id': journal.id, 'date': self.date,
            'ref': self.name, 'tr_revaluation_id': self.id, 'line_ids': commands})
        by_side = {(ml.tr_reval_line_id, ml.tr_reval_side): ml
                   for ml in move.line_ids if ml.tr_reval_line_id}
        RunLine = self.env['complete.tr.revaluation.line']
        for values in shares:
            values['move_line_id'] = by_side[(RunLine.browse(values['run_line_id']),
                                              values['side'])].id
        self.env['complete.tr.revaluation.share'].sudo().create(shares)
        self.move_id = move
        return self.action_tr_open_move()

    def action_tr_open_move(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'res_model': 'account.move',
            'res_id': self.move_id.id, 'view_mode': 'form', 'target': 'current'}

    def action_tr_discard_entry(self):
        for run in self:
            if run.state != 'draft' or not run.move_id or run.move_id.state != 'draft':
                raise UserError(self.env._('Only a draft entry of a draft run is discarded.'))
            run.move_id.unlink()
        return True

    def action_tr_post(self):
        for run in self:
            if not run.move_id:
                run.action_tr_create_entry()
            if run.move_id.state == 'draft':
                run.move_id.action_post()
        return True

    def action_tr_reverse(self):
        for run in self:
            run._tr_check_reversible()
            run.move_id._reverse_moves(
                [{'date': run.reversal_date or run.date,
                  'ref': self.env._('Reversal of %s', run.name)}], cancel=True)
        return True

    # -- posting and reversing --------------------------------------------------------------

    def _tr_check_before_post(self):
        """Called while the run's draft entry is being posted: refuse a stale or edited draft."""
        for run in self:
            if run.state != 'draft':
                raise UserError(self.env._('The run "%s" is already posted.', run.name))
            run._tr_refuse_settled()
            run._tr_refuse_stale()
            move_lines = run.move_id.line_ids
            for line in run.line_ids:
                booked = sum(move_lines.filtered(lambda ml, line=line: ml.tr_reval_line_id == line)
                             .mapped('balance'))
                if run.currency_id.compare_amounts(booked, line.difference):
                    raise UserError(self.env._(
                        'The draft entry of "%(run)s" no longer books %(line)s as computed. '
                        'Discard the draft entry and create it again.',
                        run=run.name, line=line.display_name))
            for share_line in move_lines.filtered('tr_reval_share_ids'):
                if run.currency_id.compare_amounts(
                        sum(share_line.tr_reval_share_ids.mapped('amount')),
                        abs(share_line.balance)):
                    raise UserError(self.env._(
                        'The draft entry of "%s" was changed: discard it and create it again.',
                        run.name))

    def _tr_after_post(self):
        """Match the shares that lower an open item now; keep the others open."""
        Share = self.env['complete.tr.revaluation.share'].sudo()
        for run in self:
            shares = Share.search([('run_id', '=', run.id)])
            for share in shares.filtered(lambda s: s.side == 'decrease'):
                left = share.amount
                earlier = Share.search([
                    ('item_line_id', '=', share.item_line_id.id), ('side', '=', 'increase'),
                    ('amount_open', '>', 0), ('run_id.state', '=', 'posted'),
                    ('run_id', '!=', run.id)], order='id')
                for older in earlier:
                    used = min(older.amount_open, left)
                    Share._tr_match(older.move_line_id, share.move_line_id, used, older)
                    older.amount_open = run.currency_id.round(older.amount_open - used)
                    left = run.currency_id.round(left - used)
                    if run.currency_id.is_zero(left):
                        break
                if not run.currency_id.is_zero(left):
                    Share._tr_match(share.move_line_id, share.item_line_id, left, share)
            for share in shares:
                share.write({
                    'amount_open': share.amount if share.side == 'increase' else 0.0,
                    'item_residual_currency': share.item_line_id.amount_residual_currency,
                })
            run.state = 'posted'

    def _tr_check_reversible(self):
        self.ensure_one()
        if self.state != 'posted' or not self.move_id:
            raise UserError(self.env._('Only a posted valuation run is reversed.'))
        later = self.search([('company_id', '=', self.company_id.id), ('state', '=', 'posted'),
                             ('id', '!=', self.id), ('date', '>=', self.date)])
        later = later.filtered(lambda r: r.date > self.date or r.id > self.id)
        if later:
            raise UserError(self.env._(
                'Reverse the later valuation runs first: %s.', ', '.join(later.mapped('name'))))
        Share = self.env['complete.tr.revaluation.share'].sudo()
        shares = Share.search([('run_id', '=', self.id)])
        for move_line in self.move_id.line_ids.filtered('tr_reval_line_id'):
            mine = shares.filtered(lambda s, ml=move_line: s.move_line_id == ml)
            allowed = mine.filtered(lambda s: s.side == 'decrease').item_line_id
            matched = (move_line.matched_debit_ids.debit_move_id
                       | move_line.matched_credit_ids.credit_move_id)
            # the earlier runs' lines this run's lowering shares used up are allowed too
            older = Share.search([('side', '=', 'increase'),
                                  ('run_id', '!=', self.id)]).move_line_id
            if matched - allowed - older:
                raise UserError(self.env._(
                    'The valued items of "%s" were reconciled since (a payment): undo that '
                    'reconciliation before reversing the valuation.', self.name))
        for share in shares.filtered(lambda s: s.side == 'decrease'):
            if share.item_line_id.currency_id.compare_amounts(
                    share.item_line_id.amount_residual_currency, share.item_residual_currency):
                raise UserError(self.env._(
                    'The valued items of "%s" were reconciled since (a payment): undo that '
                    'reconciliation before reversing the valuation.', self.name))

    def _tr_after_reverse(self, reversal):
        Share = self.env['complete.tr.revaluation.share'].sudo()
        for run in self:
            Share.search([('run_id', '=', run.id)]).amount_open = 0.0
            run.write({'state': 'reversed', 'reversal_move_id': reversal.id})


class CompleteTrRevaluationLine(models.Model):
    _name = 'complete.tr.revaluation.line'
    _description = 'Currency valuation line (Türkiye)'
    _order = 'run_id, account_id, partner_id, currency_id'

    run_id = fields.Many2one('complete.tr.revaluation', string='Valuation run', required=True,
                             ondelete='cascade', index=True)
    company_id = fields.Many2one(related='run_id.company_id', store=True)
    company_currency_id = fields.Many2one(related='run_id.currency_id')
    run_state = fields.Selection(related='run_id.state')
    run_has_move = fields.Boolean(compute='_compute_tr_run_has_move', string='Run has an entry')
    account_id = fields.Many2one('account.account', string='Account', required=True,
                                 readonly=True)
    partner_id = fields.Many2one('res.partner', string='Partner', readonly=True)
    currency_id = fields.Many2one('res.currency', string='Currency', required=True,
                                  readonly=True)
    amount_currency = fields.Monetary(string='Amount in currency', currency_field='currency_id',
                                      readonly=True)
    book_balance = fields.Monetary(string='Book balance', currency_field='company_currency_id',
                                   readonly=True, help='The amount in liras on the books.')
    rate_kind = fields.Selection(TR_RATE_KINDS, string='Rate kind', readonly=True)
    rate = fields.Float(digits=(16, 6), help='Liras for one unit of the currency.')
    revalued = fields.Monetary(string='Revalued', currency_field='company_currency_id',
                               compute='_compute_tr_difference', store=True)
    difference = fields.Monetary(currency_field='company_currency_id',
                                 compute='_compute_tr_difference', store=True)
    reconcilable = fields.Boolean(readonly=True)

    @api.depends('run_id.move_id')
    def _compute_tr_run_has_move(self):
        for line in self:
            line.run_has_move = bool(line.run_id.move_id)

    @api.depends('amount_currency', 'rate', 'book_balance')
    def _compute_tr_difference(self):
        for line in self:
            currency = line.run_id.currency_id
            line.revalued = currency.round(line.amount_currency * line.rate)
            line.difference = currency.round(line.revalued - line.book_balance)

    @api.depends('account_id', 'partner_id', 'currency_id')
    def _compute_display_name(self):
        for line in self:
            line.display_name = ' / '.join(filter(None, (
                line.account_id.display_name, line.partner_id.display_name,
                line.currency_id.name)))

    def write(self, vals):
        if 'rate' in vals:
            for line in self:
                if line.run_id.state != 'draft' or line.run_id.move_id:
                    raise UserError(self.env._(
                        'The rate is changed only on a draft run without an entry.'))
        return super().write(vals)

    def _tr_key(self):
        return (self.account_id, self.partner_id, self.currency_id)

    def _tr_label(self):
        kind = dict(self._fields['rate_kind']._description_selection(self.env))[self.rate_kind]
        return self.env._('Currency valuation %(currency)s at %(rate)s (%(kind)s)',
                          currency=self.currency_id.name, rate=tr_format_rate(self.rate),
                          kind=kind)

    def _tr_side_of(self, item, difference):
        """'increase' when the difference raises the item's open amount (same sign), which
        cannot be matched with it now; 'decrease' otherwise (also without an item)."""
        if item and len(item) == 1 and item.amount_residual_currency * difference > 0:
            return 'increase'
        return 'decrease'


class CompleteTrRevaluationShare(models.Model):
    """The part of a valuation line that belongs to one open item.

    A share that lowers the item's lira amount is matched with the item when the run is posted.
    A share that raises it stays open on the valuation line (``amount_open``) and is matched with
    the item's counterpart when the item is reconciled later, in proportion to the part settled.
    """
    _name = 'complete.tr.revaluation.share'
    _description = 'Currency valuation share of an open item (Türkiye)'

    run_line_id = fields.Many2one('complete.tr.revaluation.line', string='Valuation line',
                                  required=True,
                                  ondelete='cascade', index=True)
    run_id = fields.Many2one(related='run_line_id.run_id', store=True, index=True)
    company_id = fields.Many2one(related='run_line_id.company_id', store=True)
    item_line_id = fields.Many2one('account.move.line', string='Open item', required=True,
                                   ondelete='cascade', index=True)
    move_line_id = fields.Many2one('account.move.line', string='Valuation journal item',
                                   ondelete='cascade', index=True)
    side = fields.Selection([('increase', 'Raises the item'), ('decrease', 'Lowers the item')],
                            required=True)
    amount = fields.Float(digits=(16, 2), required=True)
    amount_open = fields.Float(string='Amount still open', digits=(16, 2))
    rate = fields.Float(related='run_line_id.rate')
    item_residual_currency = fields.Float(string='Open amount in currency at posting',
                                          digits=(16, 6))

    @api.model
    def _tr_match(self, first, second, amount, share):
        """A partial between two lines for ``amount`` liras only (no amount in currency, as the
        Community's own exchange difference lines are matched)."""
        if amount <= 0:
            return self.env['account.partial.reconcile']
        debit, credit = (first, second) if first.balance > 0 or (
            not first.balance and second.balance < 0) else (second, first)
        company_currency = first.company_currency_id
        return self.env['account.partial.reconcile'].sudo().create({
            'debit_move_id': debit.id, 'credit_move_id': credit.id, 'amount': amount,
            'debit_amount_currency': amount if debit.currency_id == company_currency else 0.0,
            'credit_amount_currency': amount if credit.currency_id == company_currency else 0.0,
            'tr_reval_share_id': share.id,
        })

    @api.model
    def _tr_consume(self, lines):
        """Before ``lines`` are reconciled: for each open item among them that a posted run
        raised, match the open share with the item's counterparts, in proportion to the part of
        the item they settle. The Community then counts the exchange difference from the valued
        amount."""
        shares = self.sudo().search([
            ('item_line_id', 'in', lines.ids), ('side', '=', 'increase'),
            ('amount_open', '>', 0), ('run_id.state', '=', 'posted')], order='id')
        if not shares:
            return
        valuation_lines = shares.move_line_id
        capacity = {}
        for item in shares.item_line_id:
            residual_currency = item.amount_residual_currency
            if item.currency_id.is_zero(residual_currency):
                continue
            sign = 1 if residual_currency > 0 else -1
            counterparts = lines.filtered(lambda ml, item=item, sign=sign: (
                ml != item and ml not in valuation_lines and not ml.reconciled
                and ml.account_id == item.account_id
                and (ml.amount_residual * sign < 0 or ml.amount_residual_currency * sign < 0)))
            if not counterparts:
                continue
            item_shares = shares.filtered(lambda s, item=item: s.item_line_id == item)
            rate = item_shares[:1].rate or 1.0
            covered = 0.0
            for counterpart in counterparts:
                if counterpart.currency_id == item.currency_id:
                    covered += abs(counterpart.amount_residual_currency)
                else:
                    covered += abs(counterpart.amount_residual) / rate
            fraction = min(1.0, covered / abs(residual_currency))
            for share in item_shares:
                wanted = share.amount_open if fraction >= 1.0 else \
                    item.company_currency_id.round(share.amount_open * fraction)
                for counterpart in counterparts:
                    if wanted <= 0:
                        break
                    room = capacity.setdefault(counterpart, abs(counterpart.amount_residual))
                    used = item.company_currency_id.round(min(room, wanted))
                    if used <= 0:
                        continue
                    self._tr_match(share.move_line_id, counterpart, used, share)
                    capacity[counterpart] = room - used
                    wanted -= used
                    share.amount_open = item.company_currency_id.round(share.amount_open - used)
        lines.invalidate_recordset(['amount_residual', 'amount_residual_currency', 'reconciled',
                                    'matched_debit_ids', 'matched_credit_ids'])
