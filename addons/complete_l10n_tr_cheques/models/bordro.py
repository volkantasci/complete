# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""The bordro: one operation applied to one or more cheques or notes on one date, with one
journal entry, its totals by currency and its average due date."""
from collections import defaultdict
from datetime import timedelta

from markupsafe import Markup, escape
from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import float_round, format_date, formatLang

from .cheque import TR_INTERNAL_STATES, TR_OPERATION_RULES, TR_OPERATIONS

# the company setting of each place: (kind, state) -> field
TR_PLACE_FIELDS = {
    ('cheque', 'portfolio'): 'tr_chq_portfolio_account_id',
    ('cheque', 'collection'): 'tr_chq_collection_account_id',
    ('cheque', 'collateral'): 'tr_chq_collateral_account_id',
    ('cheque', 'unpaid'): 'tr_chq_unpaid_account_id',
    ('cheque', 'given'): 'tr_chq_issued_account_id',
    ('note', 'portfolio'): 'tr_note_portfolio_account_id',
    ('note', 'collection'): 'tr_note_collection_account_id',
    ('note', 'collateral'): 'tr_note_collateral_account_id',
    ('note', 'unpaid'): 'tr_note_unpaid_account_id',
    ('note', 'given'): 'tr_note_issued_account_id',
}


TR_BORDRO_ENGINE_FIELDS = frozenset({'name', 'state', 'move_id', 'reversal_move_id'})


class CompleteTrChequeBordro(models.Model):
    _name = 'complete.tr.cheque.bordro'
    _description = 'Cheque and note bordro'
    _inherit = ['mail.thread']
    _order = 'date desc, id desc'
    _check_company_auto = True

    name = fields.Char(string='Number', default='/', readonly=True, copy=False)
    operation = fields.Selection(TR_OPERATIONS, required=True, tracking=True)
    direction = fields.Selection(
        [('received', 'Received'), ('issued', 'Issued')], compute='_compute_rules')
    needs_partner = fields.Boolean(compute='_compute_rules')
    journal_types = fields.Char(compute='_compute_rules')
    date = fields.Date(required=True, default=fields.Date.context_today, tracking=True)
    company_id = fields.Many2one(
        'res.company', required=True, index=True, default=lambda self: self.env.company)
    company_currency_id = fields.Many2one(related='company_id.currency_id',
                                          string='Company Currency')
    partner_id = fields.Many2one('res.partner', string='Partner', tracking=True,
                                 check_company=True)
    journal_id = fields.Many2one(
        'account.journal', string='Bank or Cash', tracking=True, check_company=True,
        domain="[('type', 'in', ('bank', 'cash')), ('company_id', '=', company_id)]")
    document_ids = fields.Many2many(
        'complete.tr.cheque', 'complete_tr_cheque_bordro_rel', 'bordro_id', 'document_id',
        string='Cheques and Notes', check_company=True)
    candidate_ids = fields.Many2many('complete.tr.cheque', compute='_compute_candidate_ids')
    state = fields.Selection(
        [('draft', 'Draft'), ('posted', 'Posted'), ('reversed', 'Reversed')],
        required=True, default='draft', readonly=True, copy=False, tracking=True)
    move_id = fields.Many2one('account.move', string='Journal Entry', readonly=True,
                              copy=False, check_company=True)
    reversal_move_id = fields.Many2one('account.move', string='Reversal Entry', readonly=True,
                                       copy=False, check_company=True)
    document_count = fields.Integer(compute='_compute_totals')
    currency_id = fields.Many2one('res.currency', compute='_compute_totals',
                                  help='The currency of the documents when they share one.')
    amount_total = fields.Monetary(compute='_compute_totals',
                                   help='The total when the documents share a currency.')
    totals_text = fields.Char(string='Totals', compute='_compute_totals')
    totals_html = fields.Html(string='Totals by Currency', compute='_compute_totals',
                              sanitize=False)
    average_days = fields.Integer(
        compute='_compute_average', help='Days from the bordro date to the average due date.')
    average_due_date = fields.Date(compute='_compute_average')
    note = fields.Text(string='Remarks')

    # -- computed -------------------------------------------------------------------------------

    @api.depends('operation')
    def _compute_rules(self):
        for bordro in self:
            rule = TR_OPERATION_RULES.get(bordro.operation)
            bordro.direction = rule[0] if rule else False
            bordro.needs_partner = bool(rule and rule[3])
            bordro.journal_types = ','.join(rule[4]) if rule else ''

    @api.depends('operation', 'company_id')
    def _compute_candidate_ids(self):
        Document = self.env['complete.tr.cheque']
        for bordro in self:
            rule = TR_OPERATION_RULES.get(bordro.operation)
            if not rule:
                bordro.candidate_ids = Document
                continue
            bordro.candidate_ids = Document.search([
                ('company_id', '=', bordro.company_id.id), ('direction', '=', rule[0]),
                ('state', 'in', rule[1])])

    def _tr_totals(self):
        """[(currency, total, count)] of the documents, by currency."""
        self.ensure_one()
        totals = defaultdict(lambda: [0.0, 0])
        for document in self.document_ids:
            totals[document.currency_id][0] += document.amount
            totals[document.currency_id][1] += 1
        return sorted(((cur, cur.round(t), n) for cur, (t, n) in totals.items()),
                      key=lambda row: row[0].name)

    @api.depends('document_ids.amount', 'document_ids.currency_id')
    def _compute_totals(self):
        for bordro in self:
            rows = bordro._tr_totals()
            bordro.document_count = len(bordro.document_ids)
            single = len(rows) == 1
            bordro.currency_id = rows[0][0] if single else False
            bordro.amount_total = rows[0][1] if single else 0.0
            texts = [formatLang(self.env, total, currency_obj=cur) for cur, total, _n in rows]
            bordro.totals_text = '; '.join(texts)
            bordro.totals_html = Markup('<br/>').join(
                Markup('%s (%s)') % (text, escape(self.env._('documents: %s', n)))
                for text, (_c, _t, n) in zip(texts, rows, strict=True))

    @api.depends('document_ids.amount', 'document_ids.due_date', 'document_ids.currency_id',
                 'date', 'company_id')
    def _compute_average(self):
        for bordro in self:
            days = bordro._tr_average_days()
            bordro.average_days = days if days is not None else 0
            bordro.average_due_date = (bordro.date + timedelta(days=days)) \
                if days is not None and bordro.date else False

    def _tr_average_days(self):
        """sum(weight x days from the bordro date to the due date) / sum(weight), rounded half
        up to a whole day. The weight is the amount when the documents share a currency, else
        the amount in company currency at the bordro date."""
        self.ensure_one()
        documents = self.document_ids.filtered(lambda d: d.due_date)
        if not documents or not self.date:
            return None
        company = self.company_id or self.env.company
        single = len(documents.currency_id) == 1
        weighted = weights = 0.0
        for document in documents:
            weight = document.amount if single else document.currency_id._convert(
                document.amount, company.currency_id, company, self.date)
            weighted += weight * (document.due_date - self.date).days
            weights += weight
        if not weights:
            return None
        return int(float_round(weighted / weights, precision_digits=0,
                               rounding_method='HALF-UP'))

    # -- checks ---------------------------------------------------------------------------------

    def _tr_check(self):
        self.ensure_one()
        _ = self.env._
        rule = TR_OPERATION_RULES.get(self.operation)
        if self.state != 'draft':
            raise UserError(_('Bordro %s is already posted.', self.name))
        if not self.document_ids:
            raise UserError(_('Add the cheques or notes of the bordro.'))
        direction, sources, _target, partner_rule, journal_types = rule
        labels = dict(self._fields['operation']._description_selection(self.env))
        state_labels = dict(self.env['complete.tr.cheque']._fields['state']
                            ._description_selection(self.env))
        for document in self.document_ids:
            if document.company_id != self.company_id:
                raise UserError(_('%(doc)s belongs to another company than the bordro.',
                                  doc=document.display_name))
            if document.direction != direction:
                raise UserError(_(
                    'The operation "%(op)s" does not apply to %(doc)s (%(side)s).',
                    op=labels[self.operation], doc=document.display_name,
                    side=dict(document._fields['direction']._description_selection(
                        self.env))[document.direction]))
            if document.state not in sources:
                raise UserError(_(
                    '%(doc)s is %(state)s: the operation "%(op)s" is not allowed in this '
                    'state.', doc=document.display_name, state=state_labels[document.state],
                    op=labels[self.operation]))
            last = document._tr_last_operation()
            if last and self.date < last.date:
                raise UserError(_(
                    '%(doc)s had an operation on %(last)s: the bordro date cannot be earlier.',
                    doc=document.display_name, last=format_date(self.env, last.date)))
            if document.currency_id != self.company_id.currency_id \
                    and not self._tr_has_rate(document.currency_id):
                raise UserError(_(
                    '%(currency)s has no rate for %(company)s on or before %(date)s.',
                    currency=document.currency_id.name, company=self.company_id.name,
                    date=format_date(self.env, self.date)))
            if (self.operation in ('receive', 'give') and document.partner_id
                    and document.partner_id != self.partner_id) or (
                    self.operation in ('return_customer', 'return_issued') and self.partner_id
                    and self.partner_id.commercial_partner_id
                    != document.partner_id.commercial_partner_id):
                raise UserError(_('%(doc)s names another partner (%(partner)s).',
                                  doc=document.display_name,
                                  partner=document.partner_id.display_name))
        if partner_rule and not self.partner_id:
            raise UserError(_('The operation "%s" needs a partner.', labels[self.operation]))
        if journal_types:
            if not self.journal_id:
                raise UserError(_('The operation "%s" needs a bank or cash journal.',
                                  labels[self.operation]))
            if self.journal_id.type not in journal_types:
                type_labels = dict(self.journal_id._fields['type']._description_selection(
                    self.env))
                raise UserError(_('The operation "%(op)s" needs a journal of type: %(types)s.',
                                  op=labels[self.operation],
                                  types=', '.join(type_labels[t] for t in journal_types)))
        if not self.company_id.tr_chq_journal_id:
            raise UserError(_(
                'Set the cheque and note journal of %s in the settings first.',
                self.company_id.name))

    def _tr_has_rate(self, currency):
        root = self.company_id.root_id
        return bool(self.env['res.currency.rate'].sudo().search_count([
            ('currency_id', '=', currency.id), ('name', '<=', self.date),
            ('company_id', 'in', (False, root.id))], limit=1))

    # -- the places of a document and the entry -------------------------------------------------

    def _tr_place(self, document, state, new):
        """(account, partner, internal) of the document in the given state. ``new`` is True
        for the state the operation leads to."""
        company = self.company_id
        _ = self.env._
        if state in TR_INTERNAL_STATES:
            fname = TR_PLACE_FIELDS[(document.kind, state)]
            account = company[fname]
            if not account:
                raise UserError(_(
                    'Set the account "%(setting)s" of %(company)s in the settings first.',
                    setting=company._fields[fname].get_description(self.env)['string'],
                    company=company.name))
            return account, document.partner_id or self.partner_id, True
        if state in ('collected', 'paid'):
            journal = self.journal_id
            if state == 'collected':
                methods = journal.inbound_payment_method_line_ids
            else:
                methods = journal.outbound_payment_method_line_ids
            account = journal.default_account_id
            if not company.tr_chq_bank_direct:
                account = methods.payment_account_id[:1] or account
            if not account:
                raise UserError(_('Journal %s has no account.', journal.display_name))
            return account, document.partner_id, False
        # a partner: draft (receive, give), returned, endorsed
        if state == 'endorsed':
            partner = self.partner_id if new else document.holder_partner_id
            side = 'payable'
        elif state == 'draft':
            partner = self.partner_id
            side = 'receivable' if document.direction == 'received' else 'payable'
        else:  # returned
            partner = document.partner_id
            side = 'receivable' if document.direction == 'received' else 'payable'
        if not partner:
            raise UserError(_('%s has no partner.', document.display_name))
        partner = partner.with_company(company)
        account = partner.property_account_receivable_id if side == 'receivable' \
            else partner.property_account_payable_id
        if not account:
            name = partner.display_name
            raise UserError(_('%s has no receivable account.', name) if side == 'receivable'
                            else _('%s has no payable account.', name))
        return account, partner.commercial_partner_id, False

    def _tr_document_lines(self, document, target):
        """The entry lines of one document and the carrying value it keeps afterwards."""
        company = self.company_id
        currency = document.currency_id
        sign = 1 if document.direction == 'received' else -1
        old_account, old_partner, old_internal = self._tr_place(document, document.state, False)
        new_account, new_partner, new_internal = self._tr_place(document, target, True)
        at_rate = currency._convert(document.amount, company.currency_id, company, self.date)
        old_value = document.carrying_balance if old_internal else at_rate
        new_value = old_value if new_internal else at_rate
        label = f'{self.name} {document.display_name}'
        lines = [
            self._tr_line(old_account, old_partner, -sign * old_value, -sign * document.amount,
                          currency, label),
            self._tr_line(new_account, new_partner, sign * new_value, sign * document.amount,
                          currency, label),
        ]
        difference = company.currency_id.round(sign * (old_value - new_value))
        if not company.currency_id.is_zero(difference):
            # a credit balancing line is a gain, a debit one a loss
            account = company.income_currency_exchange_account_id if difference < 0 \
                else company.expense_currency_exchange_account_id
            if not account:
                raise UserError(self.env._(
                    'Set the exchange gain and loss accounts of %s first.', company.name))
            lines.append(self._tr_line(account, document.partner_id, difference, difference,
                                       company.currency_id, label))
        return lines, (new_value if new_internal else 0.0)

    def _tr_line(self, account, partner, balance, amount_currency, currency, label):
        return (0, 0, {
            'name': label,
            'account_id': account.id,
            'partner_id': partner.id if partner else False,
            'debit': balance if balance > 0 else 0.0,
            'credit': -balance if balance < 0 else 0.0,
            'amount_currency': amount_currency,
            'currency_id': currency.id,
        })

    # -- actions --------------------------------------------------------------------------------

    def action_tr_post(self):
        self.check_access('write')
        for bordro in self:
            bordro._tr_post_one()
        return True

    def _tr_post_one(self):
        self._tr_check()
        self.document_ids.lock_for_update()
        # the states read before the lock may have changed meanwhile
        self.document_ids.invalidate_recordset()
        self.env['complete.tr.cheque.operation'].invalidate_model()
        self._tr_check()
        engine = self.sudo()
        if self.name == '/':
            engine.name = self.env['ir.sequence'].with_company(self.company_id).sudo() \
                .next_by_code('complete.tr.cheque.bordro', sequence_date=self.date) or '/'
        target = TR_OPERATION_RULES[self.operation][2]
        labels = dict(self._fields['operation']._description_selection(self.env))
        line_commands, carrying = [], {}
        for document in self.document_ids.sorted(lambda d: (d.due_date, d.id)):
            lines, carrying[document.id] = self._tr_document_lines(document, target)
            line_commands += lines
        move = self.env['account.move'].with_company(self.company_id).create({
            'move_type': 'entry',
            'journal_id': self.company_id.tr_chq_journal_id.id,
            'date': self.date,
            'ref': f'{self.name} {labels[self.operation]}',
            'line_ids': line_commands,
        })
        move.action_post()
        Operation = self.env['complete.tr.cheque.operation'].sudo()
        for document in self.document_ids:
            Operation.create({
                'document_id': document.id, 'bordro_id': self.id, 'date': self.date,
                'operation': self.operation, 'state_from': document.state,
                'state_to': target, 'partner_id': self.partner_id.id,
                'journal_id': self.journal_id.id,
                'carrying_before': document.carrying_balance,
                'carrying_after': carrying[document.id],
                'partner_before_id': document.partner_id.id,
                'holder_before_id': document.holder_partner_id.id,
                'bank_journal_before_id': document.bank_journal_id.id,
            })
            values = {'state': target, 'carrying_balance': carrying[document.id]}
            if self.operation in ('receive', 'give'):
                values['partner_id'] = self.partner_id.id
            if self.operation == 'endorse':
                values['holder_partner_id'] = self.partner_id.id
            elif document.state == 'endorsed':
                values['holder_partner_id'] = False
            if self.journal_id:
                values['bank_journal_id'] = self.journal_id.id
            if self.operation == 'withdraw':
                # back in the portfolio: at no bank any more
                values['bank_journal_id'] = False
            document.sudo().write(values)
            document.message_post(body=self.env._(
                '%(op)s with bordro %(bordro)s.', op=labels[self.operation], bordro=self.name))
        engine.write({'state': 'posted', 'move_id': move.id})

    def action_tr_reverse(self):
        """Open the reversal of the bordro, where the date of the reversing entry is chosen."""
        self.ensure_one()
        self._tr_check_can_reverse()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Reverse Bordro'),
            'res_model': 'complete.tr.cheque.reversal',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_bordro_id': self.id, 'default_date': self.date},
        }

    def _tr_check_can_reverse(self):
        _ = self.env._
        if not self.env.su and not self.env.user.has_group('account.group_account_user'):
            raise AccessError(_('Only accountants can reverse a bordro.'))
        self.check_access('write')
        if self.state != 'posted':
            raise UserError(_('Only a posted bordro can be reversed.'))
        operations = self.env['complete.tr.cheque.operation'].search(
            [('bordro_id', '=', self.id), ('reversed', '=', False)])
        for operation in operations:
            last = operation.document_id._tr_last_operation()
            if last != operation:
                raise UserError(_(
                    '%(doc)s had a later operation (bordro %(later)s): reverse that one '
                    'first.', doc=operation.document_id.display_name,
                    later=last.bordro_id.name))
        return operations

    def _tr_reverse(self, reversal_date=None):
        """Reverse the bordro, the last operation of each of its documents: its entry is
        reversed on ``reversal_date`` (by default the bordro's date) and the documents return
        to their earlier state."""
        self.ensure_one()
        _ = self.env._
        reversal_date = reversal_date or self.date
        operations = self._tr_check_can_reverse()
        if reversal_date < self.date:
            raise UserError(_('The reversal cannot be dated before the bordro (%s).',
                              format_date(self.env, self.date)))
        operations.document_id.lock_for_update()
        reversal = self.move_id._reverse_moves(
            [{'date': reversal_date, 'ref': _('Reversal of %s', self.move_id.ref)}])
        reversal.action_post()
        for operation in operations:
            operation.document_id.sudo().write({
                'state': operation.state_from,
                'carrying_balance': operation.carrying_before,
                'partner_id': operation.partner_before_id.id,
                'holder_partner_id': operation.holder_before_id.id,
                'bank_journal_id': operation.bank_journal_before_id.id,
            })
            operation.document_id.message_post(body=_(
                'Bordro %s reversed.', self.name))
        operations.sudo().write({'reversed': True})
        self.sudo().write({'state': 'reversed', 'reversal_move_id': reversal.id})
        return True

    def action_tr_print(self):
        return self.env.ref('complete_l10n_tr_cheques.tr_bordro_report').report_action(self)

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            for vals in vals_list:
                if TR_BORDRO_ENGINE_FIELDS & {k for k, v in vals.items()
                                              if v and not (k == 'name' and v == '/')
                                              and not (k == 'state' and v == 'draft')}:
                    raise UserError(self.env._(
                        'The number, state and entries of a bordro are set by posting.'))
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su:
            if TR_BORDRO_ENGINE_FIELDS & set(vals):
                raise UserError(self.env._(
                    'The number, state and entries of a bordro are set by posting.'))
            changed = {k for k in vals if k != 'note'
                       and not k.startswith(('message_', 'activity_'))}
            if changed and any(b.state != 'draft' for b in self):
                raise UserError(self.env._('A posted bordro cannot be changed.'))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _tr_unlink_only_drafts(self):
        if any(bordro.state != 'draft' for bordro in self):
            raise UserError(self.env._('Only a draft bordro can be deleted.'))


class CompleteTrChequeReversal(models.TransientModel):
    _name = 'complete.tr.cheque.reversal'
    _description = 'Reversal of a cheque and note bordro'

    bordro_id = fields.Many2one('complete.tr.cheque.bordro', required=True, ondelete='cascade')
    date = fields.Date(string='Reversal Date', required=True,
                       help='The date of the reversing entry; by default the bordro date.')

    def action_tr_confirm(self):
        self.ensure_one()
        self.bordro_id._tr_reverse(self.date)
        return {'type': 'ir.actions.act_window_close'}
