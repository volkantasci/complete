# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""The valuation of foreign-currency balances at a period end (Kur Değerlemesi, VUK 280).

A run collects every balance carried in a foreign currency on the valued accounts as it stood at
the end of its date, by account, partner and currency, values it at the TCMB buying rate and
books the difference to 646 Kambiyo Kârları or 656 Kambiyo Zararları in a draft entry.

On reconcilable accounts the difference is split over the open items (shares, see
``complete.tr.revaluation.share``). A share that lowers an item is matched with it when the run
is posted. A share that raises it stays open, and whenever part of the item is settled (when
the run is posted, for settlements dated after the valuation date, or later) a correction entry
takes the settled part of the share back, so that the Community's exchange difference of the
settlement plus the correction is exactly the difference since the valuation.
"""
from collections import Counter, defaultdict

from odoo import Command, api, fields, models
from odoo.addons.complete_l10n_tr_rates.models.tcmb_bulletin import TR_RATE_KINDS
from odoo.exceptions import UserError, ValidationError
from odoo.tools import format_date

from .res_company import tr_split_prefixes


def tr_format_rate(rate):
    """32.0 -> '32.0000', 0.316512 -> '0.316512': four decimals at least, six at most."""
    text = f'{rate:.6f}'.rstrip('0')
    whole, _dot, decimals = text.partition('.')
    return f'{whole}.{decimals.ljust(4, "0")}'


# set by the run's own actions; a user does not write them
TR_RUN_PROTECTED = frozenset(('state', 'move_id', 'reversal_move_id', 'gain_account_id',
                              'loss_account_id', 'company_id'))


def tr_item_side_currency(partial, item):
    """The amount in currency a partial takes from ``item`` (absolute)."""
    if partial.debit_move_id == item:
        return abs(partial.debit_amount_currency)
    return abs(partial.credit_amount_currency)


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
    correction_move_ids = fields.One2many(
        'account.move', 'tr_revaluation_id', string='Corrections', readonly=True,
        domain=[('tr_reval_kind', '=', 'correction')],
        help='Entries that take back the part of the valuation of an item settled after the '
             'valuation date.')
    correction_count = fields.Integer(compute='_compute_tr_correction_count',
                                      string='Corrections count')
    reversal_date = fields.Date(
        copy=False, help='Date of the reversing entry; the valuation date when empty.')
    reversal_move_id = fields.Many2one('account.move', string='Reversal', readonly=True,
                                       copy=False, check_company=True)
    gain_account_id = fields.Many2one('account.account', string='Gain account', readonly=True,
                                      copy=False, help='646, set when the entry is made.')
    loss_account_id = fields.Many2one('account.account', string='Loss account', readonly=True,
                                      copy=False, help='656, set when the entry is made.')
    total_gain = fields.Monetary(
        compute='_compute_tr_totals', currency_field='currency_id', string='Gains (646)',
        help='What the entry books to 646, gross; before the entry, the gains of the lines.')
    total_loss = fields.Monetary(
        compute='_compute_tr_totals', currency_field='currency_id', string='Losses (656)',
        help='What the entry books to 656, gross; before the entry, the losses of the lines.')
    account_warning = fields.Char(compute='_compute_tr_account_warning',
                                  string='Exchange accounts warning')

    @api.depends('date')
    def _compute_tr_name(self):
        for run in self:
            run.name = self.env._('Currency valuation %s', format_date(self.env, run.date)) \
                if run.date else self.env._('Currency valuation')

    @api.depends('line_ids.difference', 'move_id.line_ids.balance')
    def _compute_tr_totals(self):
        for run in self:
            if run.move_id:
                # the 646 and 656 lines of the entry: gains and losses gross, as booked
                differences = [-ml.balance for ml in run.move_id.line_ids
                               if not ml.tr_reval_line_id]
            else:
                differences = run.line_ids.mapped('difference')
            run.total_gain = run.currency_id.round(sum(d for d in differences if d > 0))
            run.total_loss = run.currency_id.round(-sum(d for d in differences if d < 0))

    @api.depends('correction_move_ids')
    def _compute_tr_correction_count(self):
        for run in self:
            run.correction_count = len(run.correction_move_ids)

    @api.depends('company_id.income_currency_exchange_account_id',
                 'company_id.expense_currency_exchange_account_id')
    def _compute_tr_account_warning(self):
        for run in self:
            run.account_warning = run.company_id._tr_reval_account_warning()

    @api.constrains('journal_id')
    def _check_tr_general_journal(self):
        for run in self:
            if run.journal_id and run.journal_id.type != 'general':
                raise ValidationError(self.env._(
                    'The journal of a valuation run is a general journal, not "%s".',
                    run.journal_id.display_name))

    def write(self, vals):
        # the run's own actions write through sudo (``_tr_write``); a context key would be
        # within any client's reach
        if not self.env.su:
            protected = TR_RUN_PROTECTED & set(vals)
            if protected:
                raise UserError(self.env._(
                    'The status, the entries and the accounts of a valuation run are set by '
                    'its actions (%s).', ', '.join(sorted(protected))))
            for run in self:
                if run.state == 'draft' and not run.move_id:
                    continue
                allowed = {'reversal_date'} if run.state == 'posted' else set()
                if set(vals) - allowed:
                    raise UserError(self.env._(
                        'The run "%s" has an entry: discard the draft entry to change it, or '
                        'reverse the posted run.', run.name))
        return super().write(vals)

    def _tr_write(self, vals):
        return self.sudo().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_tr_only_drafts(self):
        for run in self:
            if run.state != 'draft' or (run.move_id and run.move_id.state == 'posted'):
                raise UserError(self.env._(
                    'Only a draft valuation run is deleted; reverse a posted one.'))
        self.move_id.filtered(lambda m: m.state == 'draft').unlink()

    # -- collecting the balances at the date --------------------------------------------------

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

    def _tr_excluded_moves(self):
        """The entries of reversed runs (valuation, corrections, reversals): a reversed run
        counts as never posted, whatever the date of its reversal."""
        runs = self.sudo().search([('company_id', '=', self.company_id.id),
                                   ('state', '=', 'reversed')])
        if not runs:
            return self.env['account.move']
        return self.env['account.move'].sudo().search([('tr_revaluation_id', 'in', runs.ids)])

    def _tr_line_domain(self, accounts, excluded):
        domain = [('company_id', '=', self.company_id.id), ('parent_state', '=', 'posted'),
                  ('date', '<=', self.date), ('account_id', 'in', accounts.ids),
                  ('currency_id', '!=', self.company_id.currency_id.id)]
        if excluded:
            domain.append(('move_id', 'not in', excluded.ids))
        return domain

    def _tr_effective_date(self, line, cache):
        """The date a matching counts from: an exchange difference entry, and a correction of
        the valuation, follow the reconciliation they belong to (the Community dates its
        exchange difference at the end of the month)."""
        move = line.move_id
        if move not in cache:
            partials = move.exchange_diff_partial_ids or move.tr_reval_partial_id
            cache[move] = max(partials.mapped('max_date')) if partials else move.date
        return cache[move]

    def _tr_residuals_at_date(self, lines, excluded):
        """{line: (lira, currency)} open at the end of the date: the partials with an entry
        dated after it do not count. The partials, their lines and the settlements their entries
        follow are read once for all the lines."""
        partials = lines.matched_debit_ids | lines.matched_credit_ids
        others = partials.debit_move_id | partials.credit_move_id
        others.move_id.exchange_diff_partial_ids.mapped('max_date')
        others.move_id.tr_reval_partial_id.mapped('max_date')
        cache = {}
        result = {}
        for line in lines:
            residual, residual_currency = line.balance, line.amount_currency
            for partial in line.matched_debit_ids:
                other = partial.debit_move_id
                if other.move_id in excluded or self._tr_effective_date(other, cache) > self.date:
                    continue
                residual += partial.amount
                residual_currency += partial.credit_amount_currency
            for partial in line.matched_credit_ids:
                other = partial.credit_move_id
                if other.move_id in excluded or self._tr_effective_date(other, cache) > self.date:
                    continue
                residual -= partial.amount
                residual_currency -= partial.debit_amount_currency
            result[line] = (self.currency_id.round(residual),
                            line.currency_id.round(residual_currency))
        return result

    def _tr_collect(self):
        """{(account, partner, currency): {'amount_currency', 'book', 'reconcile', 'items'}}.

        Accounts that are not reconcilable: the posted lines up to the date. Reconcilable
        accounts: the amounts open at the end of the date, also of items settled since;
        ``items`` are [(line, lira, currency)] of the lines open in currency at the date."""
        self.ensure_one()
        accounts = self._tr_valued_accounts()
        excluded = self._tr_excluded_moves()
        Line = self.env['account.move.line'].with_company(self.company_id)
        collected = {}
        plain = accounts.filtered(lambda a: not a.reconcile)
        if plain:
            groups = Line._read_group(
                self._tr_line_domain(plain, excluded), ['account_id', 'partner_id', 'currency_id'],
                ['balance:sum', 'amount_currency:sum'])
            for account, partner, currency, balance, amount_currency in groups:
                collected[(account, partner, currency)] = {
                    'amount_currency': currency.round(amount_currency),
                    'book': self.currency_id.round(balance), 'reconcile': False, 'items': []}
        matched = accounts - plain
        if matched:
            domain = self._tr_line_domain(matched, excluded)
            late = self.env['account.partial.reconcile'].sudo().search([
                ('company_id', '=', self.company_id.id), ('max_date', '>', self.date),
                '|', ('debit_move_id.account_id', 'in', matched.ids),
                ('credit_move_id.account_id', 'in', matched.ids)])
            late_ids = (late.debit_move_id | late.credit_move_id).ids
            lines = Line.search(domain + ['|', ('reconciled', '=', False),
                                          ('id', 'in', late_ids)], order='date, id')
            for line, (residual, residual_currency) in self._tr_residuals_at_date(
                    lines, excluded).items():
                if self.currency_id.is_zero(residual) and line.currency_id.is_zero(
                        residual_currency):
                    continue
                key = (line.account_id, line.partner_id, line.currency_id)
                data = collected.setdefault(key, {
                    'amount_currency': 0.0, 'book': 0.0, 'reconcile': True, 'items': []})
                data['amount_currency'] += residual_currency
                data['book'] += residual
                if not line.currency_id.is_zero(residual_currency):
                    data['items'].append((line, residual, residual_currency))
            for (_account, _partner, currency), data in collected.items():
                if data['reconcile']:
                    data['amount_currency'] = currency.round(data['amount_currency'])
                    data['book'] = self.currency_id.round(data['book'])
        return collected

    # -- splitting a reconcilable line over its open items ----------------------------------

    def _tr_open_increase(self, items):
        """{item: lira of earlier posted runs' raising shares still open at the date}."""
        shares = self.env['complete.tr.revaluation.share'].sudo().search([
            ('item_line_id', 'in', items.ids), ('side', '=', 'increase'),
            ('run_id.state', '=', 'posted'), ('run_id', '!=', self.id)])
        cache = {}
        open_amounts = defaultdict(float)
        for share in shares:
            amount = share.amount_open
            # what a settlement after the date took back was still open at the date
            for partial in share.partial_ids.filtered(lambda p: p.tr_reval_kind == 'consume'):
                other = (partial.debit_move_id | partial.credit_move_id) - share.move_line_id
                if other and self._tr_effective_date(other[:1], cache) > self.date:
                    amount += partial.amount
            open_amounts[share.item_line_id] += amount
        return open_amounts

    def _tr_split(self, data, rate):
        """[(item, lira at the date, currency at the date, difference)] adding up to the
        group's difference; the rounding rest goes to the largest item (item is empty when the
        group has no item left open in currency)."""
        currency = self.currency_id
        items = data['items']
        Line = self.env['account.move.line']
        open_increase = self._tr_open_increase(Line.union(*[item for item, _r, _c in items]))
        parts = []
        for item, residual, residual_currency in items:
            sign = 1 if residual_currency > 0 else -1
            current = residual + sign * open_increase.get(item, 0.0)
            target = currency.round(residual_currency * rate)
            parts.append([item, residual, residual_currency, currency.round(target - current)])
        total = currency.round(currency.round(data['amount_currency'] * rate) - data['book'])
        rest = currency.round(total - sum(part[3] for part in parts))
        if not currency.is_zero(rest):
            if parts:
                biggest = max(parts, key=lambda p: abs(p[2]))
                biggest[3] = currency.round(biggest[3] + rest)
            else:
                parts.append([Line, 0.0, 0.0, rest])
        return [tuple(part) for part in parts if not currency.is_zero(part[3])]

    # -- actions ------------------------------------------------------------------------------

    def _tr_check_draft(self):
        for run in self:
            if run.state != 'draft' or run.move_id:
                raise UserError(self.env._(
                    'The run "%s" has an entry: discard the draft entry first.', run.name))

    def _tr_refuse_later(self):
        """A run is valued on what the books held at its date, earlier posted runs included;
        a posted run dated after it would be counted twice."""
        later = self.sudo().search([('company_id', '=', self.company_id.id),
                                    ('state', '=', 'posted'), ('date', '>', self.date)])
        if later:
            raise UserError(self.env._(
                'A valuation run dated after %(date)s is posted (%(runs)s): reverse it before '
                'valuing an earlier date.', date=format_date(self.env, self.date),
                runs=', '.join(later.mapped('name'))))

    def action_tr_compute(self):
        """Fill the lines: one per account, partner and currency with a difference."""
        Rate = self.env['l10n.tr.tcmb.rate']
        for run in self:
            run._tr_check_draft()
            run._tr_refuse_later()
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
        """Names of the groups whose balances at the date changed since the lines were
        computed."""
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
        self._tr_refuse_later()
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
        lines, shares = self._tr_entry_values(collected, gain_account, loss_account)
        if not lines:
            raise UserError(self.env._('There is no difference to book.'))
        commands = [Command.create(values) for values in lines]
        move = self.env['account.move'].with_company(company).create({
            'move_type': 'entry', 'journal_id': journal.id, 'date': self.date,
            'ref': self.name, 'tr_revaluation_id': self.id, 'tr_reval_kind': 'valuation',
            'line_ids': commands})
        by_sign = {(ml.tr_reval_line_id.id, ml.tr_reval_side): ml.id
                   for ml in move.line_ids if ml.tr_reval_line_id}
        for values in shares:
            values['move_line_id'] = by_sign[(values['run_line_id'], values.pop('sign'))]
        self.env['complete.tr.revaluation.share'].sudo().create(shares)
        self._tr_write({'move_id': move.id, 'journal_id': journal.id,
                        'gain_account_id': gain_account.id, 'loss_account_id': loss_account.id})
        return self.action_tr_open_move()

    def _tr_entry_values(self, collected, gain_account, loss_account):
        """([journal item values], [share values]) of the run's entry: by line and side on the
        valued accounts, 646 and 656 gross by currency, rate and side."""
        self.ensure_one()
        commands = []
        shares = []
        # gains and losses are kept apart (646 and 656 gross), by currency and rate
        counterparts = defaultdict(float)
        for line in self.line_ids:
            label = line._tr_label()
            amounts = defaultdict(float)
            if line.reconcilable:
                for item, _residual, residual_currency, difference in self._tr_split(
                        collected[line._tr_key()], line.rate):
                    sign = 'debit' if difference > 0 else 'credit'
                    amounts[sign] += difference
                    if item:
                        shares.append({
                            'run_line_id': line.id, 'item_line_id': item.id, 'sign': sign,
                            'side': ('increase' if difference * residual_currency > 0
                                     else 'decrease'),
                            'amount': abs(difference),
                            'item_residual_currency': residual_currency})
            elif not self.currency_id.is_zero(line.difference):
                amounts['debit' if line.difference > 0 else 'credit'] += line.difference
            for sign, amount in amounts.items():
                amount = self.currency_id.round(amount)
                if self.currency_id.is_zero(amount):
                    continue
                commands.append({
                    'name': label, 'account_id': line.account_id.id,
                    'partner_id': line.partner_id.id, 'currency_id': line.currency_id.id,
                    'amount_currency': 0.0, 'balance': amount,
                    'tr_reval_line_id': line.id, 'tr_reval_side': sign})
                counterparts[(line.currency_id, line.rate_kind, line.rate, label,
                              amount > 0)] -= amount
        for (currency, _kind, _rate, label, _gain), amount in counterparts.items():
            commands.append({
                'name': label, 'account_id': (gain_account if amount < 0 else loss_account).id,
                'currency_id': currency.id, 'amount_currency': 0.0, 'balance': amount})
        return commands, shares

    def action_tr_open_move(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'res_model': 'account.move',
            'res_id': self.move_id.id, 'view_mode': 'form', 'target': 'current'}

    def action_tr_open_corrections(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'res_model': 'account.move',
            'name': self.env._('Corrections'), 'view_mode': 'list,form',
            'domain': [('id', 'in', self.correction_move_ids.ids)]}

    def action_tr_discard_entry(self):
        for run in self:
            if run.state != 'draft' or not run.move_id or run.move_id.state != 'draft':
                raise UserError(self.env._('Only a draft entry of a draft run is discarded.'))
            run.move_id.unlink()
        return True

    def action_tr_post(self):
        for run in self:
            if run.state == 'posted':
                raise UserError(self.env._('The run "%s" is already posted.', run.name))
            if run.state == 'reversed':
                raise UserError(self.env._(
                    'The run "%s" is reversed: compute a new run instead.', run.name))
            if not run.move_id:
                raise UserError(self.env._(
                    'Create the entry of the run "%s" and review it before posting.', run.name))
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
            run._tr_refuse_later()
            collected = run._tr_refuse_stale()
            move = run.move_id
            changed = self.env._(
                'The draft entry of "%s" is not the one the run made (its date, journal, '
                'accounts, partners, currencies or amounts were changed): discard it and create '
                'it again.', run.name)
            if move.date != run.date or move.journal_id != run.journal_id:
                raise UserError(changed)
            expected, shares = run._tr_entry_values(
                collected, run.gain_account_id, run.loss_account_id)
            currency = run.currency_id

            def key(account, partner, line_currency, balance, amount_currency, run_line,
                    currency=currency):
                return (account, partner or False, line_currency, currency.round(balance),
                        line_currency and round(amount_currency, 6), run_line or False)
            wanted = Counter(key(v['account_id'], v.get('partner_id'), v['currency_id'],
                                 v['balance'], v['amount_currency'], v.get('tr_reval_line_id'))
                             for v in expected)
            booked = Counter(key(ml.account_id.id, ml.partner_id.id, ml.currency_id.id,
                                 ml.balance, ml.amount_currency, ml.tr_reval_line_id.id)
                             for ml in move.line_ids)
            if wanted != booked:
                raise UserError(changed)
            made = self.env['complete.tr.revaluation.share'].sudo().search(
                [('run_id', '=', run.id)])
            if len(made) != len(shares):
                raise UserError(changed)
            for share_line in move.line_ids.filtered('tr_reval_share_ids'):
                if currency.compare_amounts(
                        sum(share_line.tr_reval_share_ids.mapped('amount')),
                        abs(share_line.balance)):
                    raise UserError(changed)

    def _tr_after_post(self):
        """Settle the shares: the part of an item settled after the date is taken back by a
        correction; a lowering share's open part is matched with the item, a raising share's
        open part stays open."""
        Share = self.env['complete.tr.revaluation.share'].sudo()
        for run in self:
            currency = run.currency_id
            cache = {}
            shares = Share.search([('run_id', '=', run.id)])
            for share in shares:
                item = share.item_line_id
                at_date = abs(share.item_residual_currency)
                late = run._tr_late_partials(item, cache)
                settled_all = item.currency_id.is_zero(item.amount_residual_currency)
                taken = 0.0
                for index, partial in enumerate(late):
                    if settled_all and index == len(late) - 1:
                        part = currency.round(share.amount - taken)
                    else:
                        part = currency.round(share.amount * min(
                            1.0, tr_item_side_currency(partial, item) / at_date))
                    part = min(part, currency.round(share.amount - taken))
                    if part > 0:
                        Share.with_context(tr_reval_at_posting=True)._tr_correct(
                            partial, [(share, part)])
                        taken = currency.round(taken + part)
                left = currency.round(share.amount - taken)
                values = {'item_residual_posted': item.amount_residual_currency,
                          'amount_open': left if share.side == 'increase' else 0.0}
                if share.side == 'decrease' and left > 0:
                    earlier = Share.search([
                        ('item_line_id', '=', item.id), ('side', '=', 'increase'),
                        ('amount_open', '>', 0), ('run_id.state', '=', 'posted'),
                        ('run_id', '!=', run.id), ('company_id', '=', run.company_id.id)],
                        order='id')
                    for older in earlier:
                        used = min(older.amount_open, left)
                        Share._tr_match(older.move_line_id, share.move_line_id, used, older,
                                        'consume')
                        older.amount_open = currency.round(older.amount_open - used)
                        left = currency.round(left - used)
                        if currency.is_zero(left):
                            break
                    left = min(left, currency.round(abs(item.amount_residual)))
                    if left > 0:
                        Share._tr_match(share.move_line_id, item, left, share, 'item')
                share.write(values)
            run._tr_write({'state': 'posted'})

    def _tr_late_partials(self, item, cache):
        """The partials that settled part of ``item`` in currency after the date."""
        late = self.env['account.partial.reconcile']
        for partial in item.matched_debit_ids | item.matched_credit_ids:
            other = (partial.debit_move_id | partial.credit_move_id) - item
            if tr_item_side_currency(partial, item) and other \
                    and self._tr_effective_date(other, cache) > self.date:
                late |= partial
        return late.sorted('id')

    def _tr_posting_corrections(self):
        """Corrections made when the run was posted (settlements dated after its date) and not
        reversed since (an undone settlement reverses its correction)."""
        return self.env['account.move'].sudo().search([
            ('tr_revaluation_id', '=', self.id), ('tr_reval_kind', '=', 'correction'),
            ('tr_reval_at_posting', '=', True), ('reversal_move_ids', '=', False)])

    def _tr_check_reversible(self):
        self.ensure_one()
        if self.state != 'posted' or not self.move_id:
            raise UserError(self.env._('Only a posted valuation run is reversed.'))
        later = self.sudo().search([('company_id', '=', self.company_id.id),
                                    ('state', '=', 'posted'), ('id', '!=', self.id),
                                    ('date', '>=', self.date)])
        later = later.filtered(lambda r: r.date > self.date or r.id > self.id)
        if later:
            raise UserError(self.env._(
                'Reverse the later valuation runs first: %s.', ', '.join(later.mapped('name'))))
        shares = self.env['complete.tr.revaluation.share'].sudo().search(
            [('run_id', '=', self.id)])
        valuation_lines = self.move_id.line_ids.filtered('tr_reval_line_id')
        # what this run's lines may be matched with: the items its lowering shares lowered,
        # the earlier runs' lines they used up, and its own corrections made at posting
        allowed = shares.filtered(lambda s: s.side == 'decrease').item_line_id
        consumed = self.env['account.partial.reconcile'].sudo().search([
            ('tr_reval_kind', '=', 'consume'), ('tr_reval_share_id.run_id', '!=', self.id),
            '|', ('debit_move_id', 'in', valuation_lines.ids),
            ('credit_move_id', 'in', valuation_lines.ids)])
        allowed |= (consumed.debit_move_id | consumed.credit_move_id) - valuation_lines
        allowed |= self._tr_posting_corrections().line_ids
        refused = self.env._(
            'The valued items of "%s" were settled after the valuation was posted (a payment '
            'or a credit note): undo that reconciliation before reversing the valuation.',
            self.name)
        for move_line in valuation_lines:
            matched = (move_line.matched_debit_ids.debit_move_id
                       | move_line.matched_credit_ids.credit_move_id)
            if matched - allowed:
                raise UserError(refused)
        for share in shares.filtered(lambda s: s.side == 'decrease'):
            if share.item_line_id.currency_id.compare_amounts(
                    share.item_line_id.amount_residual_currency, share.item_residual_posted):
                raise UserError(refused)

    def _tr_after_reverse(self, moves, reversals):
        Share = self.env['complete.tr.revaluation.share'].sudo()
        reversals.sudo().write({'tr_revaluation_id': self.id, 'tr_reval_kind': 'reversal'})
        Share.search([('run_id', '=', self.id)]).amount_open = 0.0
        reversal = reversals.filtered(lambda m: m.reversed_entry_id == self.move_id)
        self._tr_write({'state': 'reversed', 'reversal_move_id': reversal[:1].id})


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
        for line in self:
            if line.run_id.state != 'draft' or line.run_id.move_id:
                raise UserError(self.env._(
                    'The lines are changed only on a draft run without an entry.'))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_tr_only_open_runs(self):
        for line in self:
            if line.run_id.state != 'draft' or line.run_id.move_id.exists():
                raise UserError(self.env._(
                    'The lines are deleted only on a draft run without an entry.'))

    def _tr_key(self):
        return (self.account_id, self.partner_id, self.currency_id)

    def _tr_label(self):
        kind = dict(self._fields['rate_kind']._description_selection(self.env))[self.rate_kind]
        return self.env._('Currency valuation %(currency)s at %(rate)s (%(kind)s)',
                          currency=self.currency_id.name, rate=tr_format_rate(self.rate),
                          kind=kind)


class CompleteTrRevaluationShare(models.Model):
    """The part of a valuation line that belongs to one open item.

    A share that lowers the item's lira amount is matched with the item when the run is posted.
    A share that raises it stays open on the valuation line (``amount_open``); whenever part of
    the item is settled, a correction entry takes back that part of the share and is matched
    with the valuation line.
    """
    _name = 'complete.tr.revaluation.share'
    _description = 'Currency valuation share of an open item (Türkiye)'

    run_line_id = fields.Many2one('complete.tr.revaluation.line', string='Valuation line',
                                  required=True, ondelete='cascade', index=True)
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
    item_residual_currency = fields.Float(string='Open amount in currency at the date',
                                          digits=(16, 6))
    item_residual_posted = fields.Float(string='Open amount in currency at posting',
                                        digits=(16, 6))
    partial_ids = fields.One2many('account.partial.reconcile', 'tr_reval_share_id',
                                  string='Matchings')

    @api.model
    def _tr_match(self, first, second, amount, share, kind):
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
            'tr_reval_share_id': share.id, 'tr_reval_kind': kind,
        })

    @api.model
    def _tr_correct(self, partial, pairs):
        """Take back ``pairs`` [(share, liras)] because ``partial`` settled part of their item:
        one entry per run, dated with the settlement, matched with the valuation lines. Its
        profit or loss first offsets the Community's exchange difference of the same partial,
        the rest goes by side (debit to the loss account, credit to the gain account)."""
        company = partial.company_id
        exchange = partial.exchange_move_id
        community_accounts = (company.income_currency_exchange_account_id
                              | company.expense_currency_exchange_account_id)
        currency = company.currency_id
        # set by the run's posting, which runs as superuser: not a client's context key
        at_posting = bool(self.env.su and self.env.context.get('tr_reval_at_posting'))
        by_run = defaultdict(list)
        for share, amount in pairs:
            by_run[share.run_id].append((share, amount))
        moves = self.env['account.move']
        for run, run_pairs in by_run.items():
            # the run's own journal and accounts, checked when its entry was made, so an
            # ordinary payment never fails on a company setting changed since
            journal = run.move_id.journal_id
            gain_account, loss_account = run.gain_account_id, run.loss_account_id
            if exchange:
                date = exchange.date
            else:
                date = journal.with_context(move_date=partial.max_date).accounting_date
            community = defaultdict(float)
            for line in exchange.line_ids:
                if line.account_id in (community_accounts | gain_account | loss_account):
                    community[line.account_id] += line.balance
            commands = []
            for share, amount in run_pairs:
                valuation = share.move_line_id
                sign = 1 if valuation.balance > 0 else -1
                label = self.env._('Settled since the valuation: %s',
                                   share.run_line_id._tr_label())
                commands.append(Command.create({
                    'name': label, 'account_id': valuation.account_id.id,
                    'partner_id': valuation.partner_id.id,
                    'currency_id': valuation.currency_id.id, 'amount_currency': 0.0,
                    'balance': -sign * amount, 'tr_reval_line_id': share.run_line_id.id}))
                profit = sign * amount   # debit-positive amount on the profit and loss
                for account, booked in community.items():
                    if booked * profit >= 0:
                        continue
                    offset = min(abs(profit), abs(booked)) * (1 if profit > 0 else -1)
                    commands.append(Command.create({
                        'name': label, 'account_id': account.id,
                        'currency_id': valuation.currency_id.id, 'amount_currency': 0.0,
                        'balance': currency.round(offset)}))
                    community[account] = currency.round(booked + offset)
                    profit = currency.round(profit - offset)
                if not currency.is_zero(profit):
                    commands.append(Command.create({
                        'name': label,
                        'account_id': (loss_account if profit > 0 else gain_account).id,
                        'currency_id': valuation.currency_id.id, 'amount_currency': 0.0,
                        'balance': profit}))
            move = self.env['account.move'].sudo().with_company(company).create({
                'move_type': 'entry', 'journal_id': journal.id, 'date': date,
                'ref': self.env._('Settled since %s', run.name),
                'tr_revaluation_id': run.id, 'tr_reval_kind': 'correction',
                'tr_reval_partial_id': partial.id, 'tr_reval_at_posting': at_posting,
                'line_ids': commands})
            move.action_post()
            account_lines = move.line_ids.filtered('tr_reval_line_id')
            for share, amount in run_pairs:
                sign = 1 if share.move_line_id.balance > 0 else -1
                account_line = account_lines.filtered(
                    lambda ml, share=share, amount=amount, sign=sign: (
                        ml.tr_reval_line_id == share.run_line_id
                        and not currency.compare_amounts(ml.balance, -sign * amount)))[:1]
                account_lines -= account_line
                self._tr_match(share.move_line_id, account_line, amount, share, 'consume')
                if share.side == 'increase':
                    share.amount_open = currency.round(max(share.amount_open - amount, 0.0))
            moves |= move
        return moves

    @api.model
    def _tr_before_reconcile(self, lines):
        """What is needed to correct the valuation after ``lines`` are reconciled: the open
        raising shares of the items among them, their open amounts in currency, and the last
        partial id. None when nothing of a posted valuation is involved."""
        foreign = lines.filtered(lambda line: line.currency_id != line.company_currency_id)
        if not foreign:
            return None
        shares = self.sudo().search([
            ('item_line_id', 'in', foreign.ids), ('side', '=', 'increase'),
            ('amount_open', '>', 0), ('run_id.state', '=', 'posted')], order='id')
        if not shares:
            return None
        before = {item: abs(item.amount_residual_currency) for item in shares.item_line_id}
        last = self.env['account.partial.reconcile'].sudo().search(
            [], order='id desc', limit=1).id or 0
        return shares, before, last

    @api.model
    def _tr_after_reconcile(self, state):
        """Take back the part of each raising share that the new partials settled, in
        proportion to the amount in currency each partial took from the item (what the
        Community actually allocated)."""
        shares, before, last = state
        items = shares.item_line_id
        items.invalidate_recordset(['amount_residual', 'amount_residual_currency',
                                    'matched_debit_ids', 'matched_credit_ids'])
        for item in items:
            if not before[item]:
                continue
            new = (item.matched_debit_ids | item.matched_credit_ids).filtered(
                lambda p, item=item: p.id > last and tr_item_side_currency(p, item)
            ).sorted('id')
            if not new:
                continue
            item_shares = shares.filtered(lambda s, item=item: s.item_line_id == item)
            start = {share: share.amount_open for share in item_shares}
            taken = defaultdict(float)
            settled_all = item.currency_id.is_zero(item.amount_residual_currency)
            currency = item.company_currency_id
            for index, partial in enumerate(new):
                fraction = min(1.0, tr_item_side_currency(partial, item) / before[item])
                pairs = []
                for share in item_shares:
                    left = currency.round(start[share] - taken[share])
                    if settled_all and index == len(new) - 1:
                        part = left
                    else:
                        part = min(left, currency.round(start[share] * fraction))
                    if part > 0:
                        pairs.append((share, part))
                        taken[share] += part
                if pairs:
                    self._tr_correct(partial, pairs)
