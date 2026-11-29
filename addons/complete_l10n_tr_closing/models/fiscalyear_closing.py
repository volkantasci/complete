# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""The year-end closing of Türkiye as steps of an OCA fiscal year closing.

Each move configuration of a closing made from a Turkish template is one step (``tr_step``); the
step computes its own lines, generates a draft entry for review, and is posted, discarded or
reversed on its own. The OCA buttons that compute and post every move at once are refused on such
a closing.
"""
import hashlib
from collections import defaultdict

from odoo import Command, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import SQL, format_date
from psycopg2.errors import LockNotAvailable

from .reflection_rule import split_prefixes

TR_STEPS = [
    ('reflect', 'Reflection of the cost accounts'),
    ('result', 'Closing of the income statement accounts'),
    ('tax', 'Tax provision and net result'),
    ('transfer', 'Transfer of the net result'),
    ('closing', 'Closing entry'),
    ('opening', 'Opening entry'),
]
TR_STEP_STATES = [
    ('todo', 'To generate'),
    ('draft', 'Draft to review'),
    ('posted', 'Posted'),
    ('empty', 'Nothing to close'),
    ('reversed', 'Reversed'),
]
DONE = ('posted', 'empty')
ACTIVE = ('draft', 'posted', 'empty')
PARTNER_TYPES = ('asset_receivable', 'liability_payable')
# MSUGT gross presentation: (source prefix, target advance prefix, opposite side)
TR_RECLASS_RULES = (
    ('120', '340', 'credit'),
    ('320', '159', 'debit'),
    ('220', '440', 'credit'),
    ('420', '259', 'debit'),
)


class AccountFiscalyearClosingTemplate(models.Model):
    _inherit = 'account.fiscalyear.closing.template'

    tr_stepwise = fields.Boolean(
        string='Turkish year-end steps',
        help='Closings made from this template run the Turkish year-end steps one by one.')


class AccountFiscalyearClosingConfigTemplate(models.Model):
    _inherit = 'account.fiscalyear.closing.config.template'

    tr_step = fields.Selection(TR_STEPS, string='Turkish step')


class AccountFiscalyearClosing(models.Model):
    _inherit = 'account.fiscalyear.closing'

    tr_stepwise = fields.Boolean(related='closing_template_id.tr_stepwise')
    tr_currency_id = fields.Many2one(related='company_id.currency_id')
    tr_tax_provision = fields.Monetary(
        string='Tax provision', currency_field='tr_currency_id',
        help="Corporate tax and other legal liabilities on the period's profit, posted by the tax "
             "step to 691 against 370.")
    tr_loss_to_580 = fields.Boolean(
        string="Move last year's loss to 580 at the opening", default=True,
        help='The opening entry opens the net loss of the period (591) as previous years\' '
             'losses (580), as the uniform chart asks for the following period.')
    tr_profit_to_570 = fields.Boolean(
        string="Move last year's profit to 570 at the opening",
        help="By the uniform chart the net profit (590) waits for the general assembly's "
             "decision on its distribution; tick this to open it as previous years' profits "
             "(570) at once.")

    tr_tax_locked = fields.Boolean(string='Tax provision locked',
                                   compute='_compute_tr_tax_locked')
    tr_reclass_move_id = fields.Many2one(
        'account.move', string='Partner reclassification entry', readonly=True, copy=False,
        help='Period-end entry moving credit-balance customers (120/220) to advances received '
             '(340/440) and debit-balance suppliers (320/420) to advances given (159/259) per '
             'MSUGT gross presentation.')
    tr_reclass_reversal_move_id = fields.Many2one(
        'account.move', string='Opening reclassification reversal', readonly=True, copy=False,
        help='Next-year opening reversal entry returning reclassified partner balances to their '
             'original receivable/payable accounts.')

    @api.depends('move_config_ids.tr_state')
    def _compute_tr_tax_locked(self):
        for closing in self:
            closing.tr_tax_locked = any(
                step.tr_step == 'tax' and step.tr_state in ACTIVE
                for step in closing.move_config_ids)

    @api.constrains('tr_tax_provision')
    def _tr_check_tax(self):
        if any(closing.tr_tax_provision < 0 for closing in self):
            raise ValidationError(self.env._('The tax provision cannot be negative.'))

    def write(self, vals):
        if 'tr_tax_provision' in vals:
            for closing in self:
                if closing.tr_tax_locked and closing.tr_currency_id.compare_amounts(
                        closing.tr_tax_provision, vals['tr_tax_provision'] or 0.0):
                    raise UserError(self.env._(
                        'The tax step is already generated: reverse it (or discard its draft) '
                        'before changing the tax provision.'))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _tr_unlink_except_posted(self):
        for closing in self:
            moves = (
                closing.move_ids
                | closing.tr_reclass_move_id
                | closing.tr_reclass_reversal_move_id
            )
            if any(move.state == 'posted' or move.posted_before for move in moves):
                raise UserError(self.env._(
                    'The closing %s has posted entries (and their reversals) in the journal; it '
                    'cannot be deleted.', closing.display_name))

    # -- OCA hooks ------------------------------------------------------------------------------

    def _prepare_config(self, tmpl_config):
        values = super()._prepare_config(tmpl_config)
        values['tr_step'] = tmpl_config.tr_step
        return values

    def _tr_refuse_bulk(self):
        if any(closing.tr_stepwise for closing in self):
            raise UserError(self.env._(
                'A Turkish year-end closing runs its steps one by one: use the buttons of each '
                'step.'))

    def button_calculate(self):
        self._tr_refuse_bulk()
        return super().button_calculate()

    def button_recalculate(self):
        self._tr_refuse_bulk()
        return super().button_recalculate()

    def button_post(self):
        self._tr_refuse_bulk()
        return super().button_post()

    def button_cancel(self):
        for closing in self.filtered('tr_stepwise'):
            if any(step.tr_state in ACTIVE for step in closing.move_config_ids):
                raise UserError(self.env._(
                    'Reverse or discard the steps of this closing before cancelling it.'))
        stepwise = self.filtered('tr_stepwise')
        stepwise.write({'state': 'cancelled'})
        return super(AccountFiscalyearClosing, self - stepwise).button_cancel()

    # -- opening a year -------------------------------------------------------------------------

    @api.model
    def _tr_open_year(self, year, company=None, template=None):
        """Create the closing of ``year`` for ``company`` from the Turkish template, with one
        configuration per step (what the form's onchanges do)."""
        company = company or self.env.company
        template = template or self.env.ref('complete_l10n_tr_closing.tr_year_end_template')
        closing = self.with_company(company).create({
            'name': str(year), 'year': year, 'company_id': company.id,
            'closing_template_id': template.id,
            'date_start': f'{year}-01-01', 'date_end': f'{year}-12-31',
            'date_opening': f'{year + 1}-01-01',
        })
        closing._onchange_year()
        closing.check_draft_moves = template.check_draft_moves
        configs = []
        for tmpl_config in template.with_company(company).move_config_ids:
            values = closing._prepare_config(tmpl_config)
            values.pop('mapping_ids', None)
            values.pop('closing_type_ids', None)
            journal = values['journal_id']
            values['journal_id'] = journal if isinstance(journal, int) else journal.id
            values['fyc_id'] = closing.id
            configs.append(values)
        self.env['account.fiscalyear.closing.config'].create(configs)
        return closing

    # -- balances and accounts ------------------------------------------------------------------

    def _tr_code(self, account):
        return account.with_company(self.company_id).code or ''

    def _tr_base_domain(self):
        self.ensure_one()
        return [('company_id', '=', self.company_id.id), ('parent_state', '=', 'posted'),
                ('date', '<=', self.date_end)]

    def _tr_period_balances(self):
        """{account: balance} of the year's posted lines, zero balances left out."""
        rows = self.env['account.move.line']._read_group(
            self._tr_base_domain() + [('date', '>=', self.date_start)],
            ['account_id'], ['balance:sum'])
        currency = self.company_id.currency_id
        return {account: currency.round(balance) for account, balance in rows
                if not currency.is_zero(balance)}

    def _tr_sum(self, balances, *prefixes):
        return sum(balance for account, balance in balances.items()
                   if self._tr_code(account).startswith(prefixes))

    def _tr_of(self, balances, *prefixes):
        return {account: balance for account, balance in balances.items()
                if self._tr_code(account).startswith(prefixes)}

    def _tr_account(self, prefix):
        """The company's account of ``prefix`` with the lowest code (690 gives 690000)."""
        accounts = self.env['account.account'].with_company(self.company_id).search([
            ('company_ids', 'parent_of', self.company_id.id), ('code', '=like', f'{prefix}%'),
        ]).filtered(lambda account: account.account_type != 'off_balance')
        if not accounts:
            raise UserError(self.env._(
                'The company %(company)s has no account whose code begins with %(prefix)s.',
                company=self.company_id.display_name, prefix=prefix))
        return accounts.sorted(lambda account: (len(self._tr_code(account)),
                                                self._tr_code(account)))[0]

    def _tr_line(self, account, amount, label, partner=None, currency=None, amount_currency=0.0):
        """A move line of ``amount`` (debit when positive) or None when it rounds to zero."""
        company_currency = self.company_id.currency_id
        amount = company_currency.round(amount)
        foreign = currency and currency != company_currency
        if company_currency.is_zero(amount) and not (
                foreign and not currency.is_zero(amount_currency)):
            return None
        values = {
            'account_id': account.id, 'name': label,
            'debit': amount if amount > 0 else 0.0, 'credit': -amount if amount < 0 else 0.0,
            'partner_id': partner.id if partner else False,
        }
        if foreign:
            values.update(currency_id=currency.id,
                          amount_currency=currency.round(amount_currency))
        return values

    def _tr_accounts_text(self, accounts):
        return ', '.join(sorted(self._tr_code(account) for account in accounts))

    # -- the lines of each step ------------------------------------------------------------------

    def _tr_lines_reflect(self):
        _ = self.env._
        balances = self._tr_period_balances()
        # 7/B is refused whatever the rules say: a rule made for it would close it as 7/A
        seven_b = self._tr_of(balances, '79')
        if seven_b:
            raise UserError(_(
                'These accounts of the 7/B alternative (790 to 799) have a balance: %s. This '
                'closing follows the 7/A alternative; 7/B is not supported. Close these accounts '
                'by hand before this step.', self._tr_accounts_text(seven_b)))
        Rule = self.env['complete.tr.reflection.rule']
        Rule._tr_fill_defaults(self.company_id)
        rules = Rule.search([('company_id', '=', self.company_id.id)])
        claimed = {}
        lines = []
        for rule in rules:
            reflection_prefix = rule.reflection_prefix.strip()
            cost_prefixes = tuple(split_prefixes(rule.cost_prefixes))
            costs = {account: balance for account, balance in balances.items()
                     if self._tr_code(account).startswith(cost_prefixes)
                     and not self._tr_code(account).startswith(reflection_prefix)}
            reflections = self._tr_of(balances, reflection_prefix)
            for account in list(costs) + list(reflections):
                if account in claimed:
                    raise UserError(_(
                        'The account %(code)s falls under two reflection rules: %(first)s and '
                        '%(second)s.', code=self._tr_code(account), first=claimed[account].name,
                        second=rule.name))
                claimed[account] = rule
            if not costs and not reflections:
                continue
            total = sum(costs.values()) + sum(reflections.values())
            remaining = dict(reflections)
            if not self.company_id.currency_id.is_zero(total):
                target_prefix = (rule.target_prefix or '').strip()
                if not target_prefix:
                    raise UserError(_(
                        'The accounts of "%(rule)s" do not net to zero (%(amount)s); they have no '
                        'account to be reflected to.', rule=rule.name, amount=total))
                reflection = self._tr_account(reflection_prefix)
                label = _('Reflection: %s', rule.name)
                lines += [self._tr_line(self._tr_account(target_prefix), total, label),
                          self._tr_line(reflection, -total, label)]
                remaining[reflection] = remaining.get(reflection, 0.0) - total
            for account, balance in remaining.items():
                lines.append(self._tr_line(account, -balance, _(
                    'Reflection account closed against the cost accounts')))
            for account, balance in costs.items():
                lines.append(self._tr_line(account, -balance, _(
                    'Cost account closed to its reflection account')))
        unclaimed = [account for account in balances
                     if self._tr_code(account).startswith('7') and account not in claimed]
        if unclaimed:
            raise UserError(_(
                'These accounts of class 7 have a balance but no reflection rule: %s. Add them to '
                'a rule under Configuration > Fiscal Year Closing > Cost Reflection Rules (7/A).',
                self._tr_accounts_text(unclaimed)))
        return lines

    def _tr_lines_result(self):
        _ = self.env._
        balances = self._tr_period_balances()
        inflation = self._tr_of(balances, '697', '698')
        if inflation:
            raise UserError(_(
                'Close the inflation adjustment accounts by their own rules first: %s.',
                self._tr_accounts_text(inflation)))
        income = {account: balance for account, balance in balances.items()
                  if self._tr_code(account).startswith('6')
                  and not self._tr_code(account).startswith('69')}
        if not income:
            return []
        lines = [self._tr_line(account, -balance, _('Closed to 690 Net profit or loss'))
                 for account, balance in income.items()]
        lines.append(self._tr_line(self._tr_account('690'), sum(income.values()),
                                   _('Profit or loss for the period')))
        return lines

    def _tr_lines_tax(self):
        _ = self.env._
        balances = self._tr_period_balances()
        tax = self.tr_tax_provision
        lines = []
        provisions = self._tr_of(balances, '691')
        if not self.tr_currency_id.is_zero(tax):
            account_691 = self._tr_account('691')
            label = _("Provision for taxes on the period's profit")
            lines += [self._tr_line(account_691, tax, label),
                      self._tr_line(self._tr_account('370'), -tax, label)]
            provisions[account_691] = provisions.get(account_691, 0.0) + tax
        results = self._tr_of(balances, '690')
        if not results and not provisions:
            return []
        lines += [self._tr_line(account, -balance, _('Closed to 692 Net profit or loss'))
                  for account, balance in list(results.items()) + list(provisions.items())]
        lines.append(self._tr_line(
            self._tr_account('692'), sum(results.values()) + sum(provisions.values()),
            _('Net profit or loss for the period')))
        return lines

    def _tr_lines_transfer(self):
        _ = self.env._
        balances = self._tr_period_balances()
        nets = self._tr_of(balances, '692')
        if not nets:
            return []
        lines = [self._tr_line(account, -balance, _('Closed to the balance sheet'))
                 for account, balance in nets.items()]
        net = sum(nets.values())
        if net < 0:
            lines.append(self._tr_line(self._tr_account('590'), net,
                                       _('Net profit for the period')))
        else:
            lines.append(self._tr_line(self._tr_account('591'), net,
                                       _('Net loss for the period')))
        return lines

    def _tr_lines_closing(self):
        _ = self.env._
        currency = self.company_id.currency_id
        rows = self.env['account.move.line']._read_group(
            self._tr_base_domain(), ['account_id', 'partner_id', 'currency_id'],
            ['balance:sum', 'amount_currency:sum'])
        income_statement = defaultdict(float)
        groups = defaultdict(lambda: [0.0, 0.0])
        for account, partner, line_currency, balance, amount_currency in rows:
            code = self._tr_code(account)
            if code.startswith(('6', '7')):
                income_statement[account] += balance
                continue
            if account.account_type == 'off_balance':
                continue
            keep_partner = account.reconcile or account.account_type in PARTNER_TYPES
            foreign = line_currency if line_currency and line_currency != currency else None
            key = (account, partner if keep_partner else None, foreign)
            groups[key][0] += balance
            groups[key][1] += amount_currency if foreign else 0.0
        left = [account for account, balance in income_statement.items()
                if not currency.is_zero(balance)]
        if left:
            period = self._tr_period_balances()
            recent = [account for account in left if account in period]
            if recent:
                raise UserError(_(
                    'These income statement or cost accounts got entries in %(year)s after the '
                    'earlier steps were posted: %(accounts)s. Reverse the steps back to the '
                    'first one concerned and run them again.',
                    year=self.year, accounts=self._tr_accounts_text(recent)))
            raise UserError(_(
                'These income statement or cost accounts still have a balance from before '
                '%(year)s (an earlier year was not closed): %(accounts)s.',
                year=self.year, accounts=self._tr_accounts_text(left)))
        lines = []
        for (account, partner, foreign), (balance, amount_currency) in sorted(
                groups.items(), key=lambda item: (self._tr_code(item[0][0]),
                                                  item[0][1].id if item[0][1] else 0,
                                                  item[0][2].id if item[0][2] else 0)):
            lines.append(self._tr_line(account, -balance, _('Closing entry'), partner=partner,
                                       currency=foreign, amount_currency=-amount_currency))
        return lines

    def _tr_lines_opening(self):
        _ = self.env._
        closing_step = self.move_config_ids.filtered(lambda step: step.tr_step == 'closing')
        source = closing_step.move_id
        if not source or source.state != 'posted':
            return []
        remap = {}
        if self.tr_loss_to_580:
            remap['591'] = (self._tr_account('580'),
                            _("Last year's net loss to previous years' losses"))
        if self.tr_profit_to_570:
            remap['590'] = (self._tr_account('570'),
                            _("Last year's net profit to previous years' profits"))
        lines = []
        for line in source.line_ids:
            account, label = line.account_id, _('Opening entry')
            for prefix, (target, target_label) in remap.items():
                if self._tr_code(account).startswith(prefix):
                    account, label = target, target_label
            lines.append(self._tr_line(account, -line.balance, label, partner=line.partner_id,
                                       currency=line.currency_id,
                                       amount_currency=-line.amount_currency))
        return lines

    # -- state ----------------------------------------------------------------------------------

    def _tr_sync_state(self):
        for closing in self:
            steps = closing.move_config_ids.filtered('enabled')
            if steps and all(step.tr_state in DONE for step in steps):
                state = 'posted'
            elif any(step.tr_state in ACTIVE for step in steps):
                state = 'calculated'
            else:
                state = 'draft'
            values = {'state': state}
            if state != 'draft' and not closing.calculation_date:
                values['calculation_date'] = fields.Datetime.now()
            closing.write(values)

    def _tr_check_open(self):
        if self.state == 'cancelled':
            raise UserError(self.env._(
                'The closing %s is cancelled: set it back to draft first.', self.display_name))

    def _tr_step_lines(self, step):
        return [line for line in getattr(self, f'_tr_lines_{step.tr_step}')() if line]

    def _tr_fingerprint(self, lines):
        """A digest of the lines, each amount rounded with its currency's precision (the
        company currency for the balance, the line currency for the amount in currency)."""
        self.ensure_one()
        company_digits = self.company_id.currency_id.decimal_places
        Currency = self.env['res.currency']

        def digits(line):
            currency_id = line.get('currency_id')
            return Currency.browse(currency_id).decimal_places if currency_id else company_digits
        rows = sorted(
            (line['account_id'], line.get('partner_id') or 0, line.get('currency_id') or 0,
             round(line['debit'] - line['credit'], company_digits),
             round(line.get('amount_currency', 0.0), digits(line)))
            for line in lines)
        return hashlib.sha256(repr(rows).encode()).hexdigest()

    def _tr_check_drafts(self):
        if not self.check_draft_moves:
            return
        drafts = self.env['account.move'].search([
            ('company_id', '=', self.company_id.id), ('state', '=', 'draft'),
            ('date', '>=', self.date_start), ('date', '<=', self.date_end),
            ('fyc_id', '!=', self.id),
        ])
        if drafts:
            raise UserError(self.env._(
                'Post or delete the draft entries of the year first: %s.',
                ', '.join(drafts.mapped(lambda move: f'{move.date} {move.ref or move.name}'))))

    # -- MSUGT partner-level opposite-balance reclassification ----------------------------------

    def _tr_reclass_journal(self):
        self.ensure_one()
        closing_step = self.move_config_ids.filtered(lambda s: s.tr_step == 'closing')[:1]
        if closing_step and closing_step.journal_id:
            return closing_step.journal_id
        journal = self.env['account.journal'].search([
            ('company_id', '=', self.company_id.id), ('type', '=', 'general'),
        ], limit=1)
        if not journal:
            raise UserError(self.env._(
                'The company %s has no general journal.', self.company_id.display_name))
        return journal

    def _tr_lines_partner_reclass(self):
        """Build balanced lines reclassifying partner-level opposite balances per MSUGT."""
        _ = self.env._
        currency = self.company_id.currency_id
        rows = self.env['account.move.line']._read_group(
            self._tr_base_domain(), ['account_id', 'partner_id', 'currency_id'],
            ['balance:sum', 'amount_currency:sum'])
        groups = defaultdict(lambda: [0.0, 0.0])
        for account, partner, line_currency, balance, amount_currency in rows:
            if not partner or account.account_type == 'off_balance':
                continue
            code = self._tr_code(account)
            if not any(code.startswith(rule[0]) for rule in TR_RECLASS_RULES):
                continue
            foreign = line_currency if line_currency and line_currency != currency else None
            key = (account, partner, foreign)
            groups[key][0] += balance
            groups[key][1] += amount_currency if foreign else 0.0
        lines = []
        for (account, partner, foreign), (balance, amount_currency) in sorted(
                groups.items(), key=lambda item: (self._tr_code(item[0][0]),
                                                  item[0][1].id,
                                                  item[0][2].id if item[0][2] else 0)):
            if currency.is_zero(balance):
                continue
            code = self._tr_code(account)
            for source_prefix, target_prefix, wrong_side in TR_RECLASS_RULES:
                if not code.startswith(source_prefix):
                    continue
                if wrong_side == 'credit' and balance < 0:
                    target = self._tr_account(target_prefix)
                    label = _('MSUGT partner reclassification (%s -> %s)', code,
                              self._tr_code(target))
                    lines.append(self._tr_line(
                        account, -balance, label, partner=partner,
                        currency=foreign, amount_currency=-amount_currency))
                    lines.append(self._tr_line(
                        target, balance, label, partner=partner,
                        currency=foreign, amount_currency=amount_currency))
                elif wrong_side == 'debit' and balance > 0:
                    target = self._tr_account(target_prefix)
                    label = _('MSUGT partner reclassification (%s -> %s)', code,
                              self._tr_code(target))
                    lines.append(self._tr_line(
                        target, balance, label, partner=partner,
                        currency=foreign, amount_currency=amount_currency))
                    lines.append(self._tr_line(
                        account, -balance, label, partner=partner,
                        currency=foreign, amount_currency=-amount_currency))
                break
        return [line for line in lines if line]

    def action_tr_reclassify_partner_balances(self):
        """Create a draft year-end reclassification move for opposite-side partner balances."""
        self.ensure_one()
        _ = self.env._
        if not self.tr_stepwise:
            raise UserError(_('Partner balance reclassification applies to Turkish closings only.'))
        if not self.env.su and not self.env.user.has_group('account.group_account_manager'):
            raise AccessError(_(
                'Only an accounting administrator may generate year-end reclassification entries.'))
        self._tr_check_open()
        closing_step = self.move_config_ids.filtered(lambda s: s.tr_step == 'closing')[:1]
        if closing_step and closing_step.tr_state in ACTIVE:
            raise UserError(_(
                'Reverse or discard the closing entry before generating a partner '
                'reclassification entry.'))
        if self.tr_reclass_move_id and self.tr_reclass_move_id.state != 'cancel':
            raise UserError(_('A partner reclassification entry already exists for %s.', self.year))
        lines = self._tr_lines_partner_reclass()
        if not lines:
            raise UserError(_(
                'No partner has an opposite-side balance on 120, 220, 320, or 420 as of %s.',
                format_date(self.env, self.date_end)))
        move = self.env['account.move'].with_company(self.company_id).create({
            'move_type': 'entry',
            'journal_id': self._tr_reclass_journal().id,
            'date': self.date_end,
            'ref': _('MSUGT Partner Reclassification %s', self.year),
            'line_ids': [Command.create(line) for line in lines],
        })
        self.tr_reclass_move_id = move.id
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'view_mode': 'form',
            'res_id': move.id,
            'target': 'current',
        }

    def action_tr_reverse_partner_reclassification(self):
        """Create a draft next-year opening reversal of the posted partner reclassification."""
        self.ensure_one()
        _ = self.env._
        if not self.tr_stepwise:
            raise UserError(_('Partner balance reclassification applies to Turkish closings only.'))
        if not self.env.su and not self.env.user.has_group('account.group_account_manager'):
            raise AccessError(_(
                'Only an accounting administrator may generate year-end reclassification entries.'))
        self._tr_check_open()
        source = self.tr_reclass_move_id
        if not source or source.state != 'posted':
            raise UserError(_(
                'Post the partner reclassification entry before generating its opening reversal.'))
        if self.tr_reclass_reversal_move_id and self.tr_reclass_reversal_move_id.state != 'cancel':
            raise UserError(_(
                'An opening reclassification reversal already exists for %s.', self.year))
        lines = [
            self._tr_line(
                line.account_id, -line.balance,
                _('Opening reversal: %s', line.name),
                partner=line.partner_id,
                currency=line.currency_id,
                amount_currency=-line.amount_currency,
            )
            for line in source.line_ids
        ]
        lines = [line for line in lines if line]
        move = self.env['account.move'].with_company(self.company_id).create({
            'move_type': 'entry',
            'journal_id': source.journal_id.id,
            'date': self.date_opening,
            'ref': _('Opening Reversal of Partner Reclassification %s', self.year),
            'line_ids': [Command.create(line) for line in lines],
        })
        self.tr_reclass_reversal_move_id = move.id
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'view_mode': 'form',
            'res_id': move.id,
            'target': 'current',
        }


class AccountFiscalyearClosingConfig(models.Model):
    _inherit = 'account.fiscalyear.closing.config'

    tr_step = fields.Selection(TR_STEPS, string='Turkish step')
    tr_empty = fields.Boolean(string='Nothing to close', readonly=True, copy=False)
    tr_fingerprint = fields.Char(string='Generation fingerprint', readonly=True, copy=False)
    tr_state = fields.Selection(TR_STEP_STATES, string='Step state', compute='_compute_tr_state')

    @api.depends('tr_empty', 'move_id.state', 'move_id.reversal_move_ids.state')
    def _compute_tr_state(self):
        for step in self:
            move = step.move_id
            if step.tr_empty:
                step.tr_state = 'empty'
            elif not move or move.state == 'cancel':
                step.tr_state = 'todo'
            elif move.state == 'draft':
                step.tr_state = 'draft'
            elif move.reversal_move_ids.filtered(lambda rev: rev.state == 'posted'):
                step.tr_state = 'reversed'
            else:
                step.tr_state = 'posted'

    def moves_create(self):
        if self.tr_step:
            raise UserError(self.env._('Generate a Turkish step with its own button.'))
        return super().moves_create()

    # -- helpers --------------------------------------------------------------------------------

    def _tr_siblings(self):
        return self.fyc_id.move_config_ids.filtered(lambda step: step.enabled and step.tr_step)

    def _tr_before(self):
        return self._tr_siblings().filtered(lambda step: (step.sequence, step.id)
                                            < (self.sequence, self.id))

    def _tr_after(self):
        return self._tr_siblings().filtered(lambda step: (step.sequence, step.id)
                                            > (self.sequence, self.id))

    def _tr_label(self):
        return dict(self._fields['tr_step']._description_selection(self.env)).get(
            self.tr_step, self.name)

    def _tr_open_move(self):
        return {
            'type': 'ir.actions.act_window', 'res_model': 'account.move', 'view_mode': 'form',
            'res_id': self.move_id.id, 'target': 'current',
        }

    def _tr_lock(self):
        """Lock the step rows so two users cannot run the same step at once."""
        try:
            with self.env.cr.savepoint(flush=False):
                self.env.cr.execute(SQL(
                    'SELECT id FROM %s WHERE id IN %s FOR UPDATE NOWAIT',
                    SQL.identifier(self._table), tuple(self.ids)))
        except LockNotAvailable:
            raise UserError(self.env._(
                'Another user is working on this step right now; try again in a moment.')
            ) from None
        self.invalidate_recordset()

    def _tr_missing_before(self):
        missing = self._tr_before().filtered(lambda step: step.tr_state not in DONE)
        if missing:
            raise UserError(self.env._(
                'Post the earlier steps first: %s.',
                ', '.join(step._tr_label() for step in missing)))
        closing = self.fyc_id
        previous = self.search([
            ('fyc_id.company_id', '=', closing.company_id.id),
            ('fyc_id.year', '=', closing.year - 1), ('fyc_id.state', '!=', 'cancelled'),
            ('fyc_id.closing_template_id.tr_stepwise', '=', True),
            ('tr_step', '=', 'opening'), ('enabled', '=', True)], limit=1)
        if previous and previous.tr_state not in DONE:
            raise UserError(self.env._(
                'Generate and post the step "%(step)s" of %(year)s (the entry dated %(date)s) '
                'first: the closing of %(next)s starts from it.',
                step=previous._tr_label(), year=previous.fyc_id.year,
                date=format_date(self.env, previous.fyc_id.date_opening), next=closing.year))
        for step in self._tr_before().filtered('tr_empty'):
            if closing._tr_step_lines(step):
                raise UserError(self.env._(
                    'The step "%s" found nothing to close when it ran, but now it would: reset '
                    'it with Reverse and run it again.', step._tr_label()))

    def _tr_before_post(self):
        """Checks before a step's draft entry is posted, whichever way it is posted."""
        self._tr_lock()
        closing = self.fyc_id
        closing._tr_check_open()
        self._tr_missing_before()
        closing._tr_check_drafts()
        if self.tr_fingerprint and closing._tr_fingerprint(
                closing._tr_step_lines(self)) != self.tr_fingerprint:
            raise UserError(self.env._(
                'The balances behind the step "%s" changed since its entry was generated: '
                'discard the draft and generate it again.', self._tr_label()))

    def _tr_before_reversal(self):
        """Checks (and the unreconciling of the opening) before a step's entry is reversed."""
        self._tr_lock()
        _ = self.env._
        closing = self.fyc_id
        later = self._tr_after().filtered(lambda step: step.tr_state in ACTIVE)
        if later:
            raise UserError(_(
                'Reverse the later steps first: %s.',
                ', '.join(step._tr_label() for step in later)))
        if self.tr_step in ('closing', 'opening'):
            following = self.env['account.fiscalyear.closing'].search([
                ('company_id', '=', closing.company_id.id), ('year', '>', closing.year),
                ('closing_template_id.tr_stepwise', '=', True)])
            if any(step.tr_state in ACTIVE for step in following.move_config_ids):
                raise UserError(_(
                    'The closing of a later year has steps already; reverse those first.'))
        if self.tr_step == 'opening' and self.move_id:
            closing_move = self._tr_siblings().filtered(
                lambda step: step.tr_step == 'closing').move_id
            lines = self.move_id.line_ids.filtered(
                lambda line: line.matched_debit_ids or line.matched_credit_ids)
            partners = (lines.matched_debit_ids.debit_move_id
                        | lines.matched_credit_ids.credit_move_id) - self.move_id.line_ids
            if partners.move_id - closing_move:
                raise UserError(_(
                    'Lines of the opening entry are reconciled with other entries; undo those '
                    'reconciliations first.'))
            lines.remove_move_reconcile()

    def _tr_after_post(self):
        if self.tr_step == 'opening':
            self._tr_match_opening()

    # -- the buttons of a step ------------------------------------------------------------------

    def action_tr_generate(self):
        self.ensure_one()
        self._tr_lock()
        _ = self.env._
        closing = self.fyc_id
        if not self.tr_step:
            raise UserError(_('This configuration is no Turkish step.'))
        closing._tr_check_open()
        if self.tr_state in ACTIVE:
            raise UserError(_(
                'The step "%(step)s" already ran for %(year)s. Reverse it (or discard its draft) '
                'before running it again.', step=self._tr_label(), year=closing.year))
        self._tr_missing_before()
        closing._tr_check_drafts()
        date = closing.date_opening if self.tr_step == 'opening' else closing.date_end
        lines = closing._tr_step_lines(self)
        self.date = date
        if not lines:
            self.write({'tr_empty': True, 'move_id': False, 'tr_fingerprint': False})
            closing._tr_sync_state()
            return True
        move = self.env['account.move'].with_company(closing.company_id).create({
            'move_type': 'entry', 'journal_id': self.journal_id.id, 'date': date,
            'ref': f'{self.name} {closing.year}', 'fyc_id': closing.id,
            'closing_type': self.move_type,
            'line_ids': [Command.create(line) for line in lines],
        })
        self.write({'move_id': move.id, 'tr_empty': False,
                    'tr_fingerprint': closing._tr_fingerprint(lines)})
        closing._tr_sync_state()
        if self.env.context.get('tr_open_move'):
            return self._tr_open_move()
        return True

    def action_tr_post(self):
        """Post the step's draft; the checks and the follow-up run in ``account.move._post``."""
        self.ensure_one()
        self._tr_lock()
        if self.tr_state != 'draft':
            raise UserError(self.env._('Only a draft entry of a step can be posted.'))
        self.move_id.action_post()
        return True

    def action_tr_discard(self):
        self.ensure_one()
        self._tr_lock()
        if self.tr_state != 'draft':
            raise UserError(self.env._('Only a draft entry of a step can be discarded.'))
        move = self.move_id
        self.write({'move_id': False, 'tr_fingerprint': False})
        move.unlink()
        self.fyc_id._tr_sync_state()
        return True

    def action_tr_reverse(self):
        """Reverse the step; the checks run in ``_tr_before_reversal`` (also from ``_post``)."""
        self.ensure_one()
        self._tr_lock()
        _ = self.env._
        if self.tr_state not in DONE:
            raise UserError(_('Only a posted step can be reversed.'))
        if self.tr_state == 'empty':
            self._tr_before_reversal()
            self.tr_empty = False
            self.fyc_id._tr_sync_state()
            return True
        move = self.move_id
        move._reverse_moves([{
            'date': move.date, 'ref': _('Reversal of %s', move.ref or move.name),
        }], cancel=True)
        return True

    def action_tr_open_move(self):
        self.ensure_one()
        return self._tr_open_move()

    def _tr_match_opening(self):
        """Reconcile each closing line of a reconcilable account with its opening mirror."""
        closing_step = self._tr_siblings().filtered(lambda step: step.tr_step == 'closing')
        opening_lines = self.move_id.line_ids.filtered(lambda line: line.account_id.reconcile)
        for closing_line in closing_step.move_id.line_ids.filtered(
                lambda line: line.account_id.reconcile and not line.reconciled):
            mirror = opening_lines.filtered(
                lambda line, cl=closing_line: line.account_id == cl.account_id
                and line.partner_id == cl.partner_id and line.currency_id == cl.currency_id
                and line.company_currency_id.is_zero(line.balance + cl.balance)
                and not line.reconciled)[:1]
            if mirror:
                (closing_line | mirror).reconcile()


class AccountMove(models.Model):
    _inherit = 'account.move'

    def button_draft(self):
        """A step's posted entry is reset to draft only when it could be reversed: never while
        a later step (or a later year's closing) has run, so two steps never have drafts at
        once."""
        steps = self.env['account.fiscalyear.closing.config']
        if self.filtered('fyc_id'):
            steps = steps.sudo().search([('move_id', 'in', self.filtered('fyc_id').ids),
                                         ('tr_step', '!=', False)])
            steps = steps.filtered(lambda step: step.move_id.state == 'posted')
            if steps and not self.env.su \
                    and not self.env.user.has_group('account.group_account_manager'):
                raise AccessError(self.env._(
                    'Only an accounting administrator may post or reverse the year-end entries '
                    'of Türkiye.'))
            steps = steps.sudo(self.env.su)
            for step in steps:
                step._tr_before_reversal()
        result = super().button_draft()
        steps.fyc_id._tr_sync_state()
        return result

    def _post(self, soft=True):
        """A step's entry is checked and followed up however it is posted: from the step's
        button, from the entry form, or with a bulk Post; the same for a step's reversal.

        Ordinary entries are left alone without a query: only moves of a fiscal year closing, or
        reversals of one, are looked at. The steps are found with sudo (the OCA closing models
        are for accounting administrators only); posting or reversing a Turkish step's entry is
        then refused to anyone who is not an accounting administrator, the group that runs the
        steps."""
        own = self.filtered('fyc_id')
        reversals = self.filtered(lambda move: move.reversed_entry_id.fyc_id)
        if not own and not reversals:
            return super()._post(soft=soft)
        Step = self.env['account.fiscalyear.closing.config'].sudo()
        steps = Step.search([('move_id', 'in', own.ids), ('tr_step', '!=', False)]) \
            if own else Step
        steps = steps.filtered(lambda step: step.move_id.state == 'draft')
        originals = reversals.reversed_entry_id.filtered(
            lambda move: move.sudo().fyc_id.closing_template_id.tr_stepwise)
        reversed_steps = Step.search(
            [('move_id', 'in', originals.ids), ('tr_step', '!=', False)]) if originals else Step
        if (steps or originals) and not self.env.su \
                and not self.env.user.has_group('account.group_account_manager'):
            raise AccessError(self.env._(
                'Only an accounting administrator may post or reverse the year-end entries of '
                'Türkiye.'))
        for original in originals:
            if original.reversal_move_ids.filtered(
                    lambda move: move.state == 'posted' and move not in self):
                raise UserError(self.env._(
                    'The year-end entry %s is already reversed.', original.display_name))
        steps = steps.sudo(self.env.su)
        reversed_steps = reversed_steps.sudo(self.env.su)
        for step in steps:
            step._tr_before_post()
        for step in reversed_steps:
            step._tr_before_reversal()
        posted = super()._post(soft=soft)
        for step in steps.filtered(lambda step: step.move_id.state == 'posted'):
            step._tr_after_post()
        (steps | reversed_steps).fyc_id._tr_sync_state()
        return posted
