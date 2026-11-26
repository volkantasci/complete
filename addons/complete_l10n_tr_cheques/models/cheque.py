# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""A cheque or note of the portfolio, received or issued, and the history of its operations."""
from odoo import api, fields, models
from odoo.exceptions import UserError

TR_STATES = [
    ('draft', 'Draft'),
    ('portfolio', 'In Portfolio'),
    ('collection', 'Sent for Collection'),
    ('collateral', 'Given as Collateral'),
    ('endorsed', 'Endorsed'),
    ('collected', 'Collected'),
    ('unpaid', 'Unpaid'),
    ('given', 'Given'),
    ('paid', 'Paid'),
    ('returned', 'Returned'),
]

TR_OPERATIONS = [
    ('receive', 'Received from a Customer'),
    ('return_customer', 'Returned to the Customer'),
    ('endorse', 'Endorsed to a Supplier'),
    ('send_collection', 'Sent to a Bank for Collection'),
    ('send_collateral', 'Given to a Bank as Collateral'),
    ('withdraw', 'Taken Back from the Bank'),
    ('collect_cash', 'Collected in Cash'),
    ('collect_bank', 'Collected at the Bank'),
    ('unpaid', 'Unpaid (without Funds or Protested)'),
    ('give', 'Given to a Supplier'),
    ('pay', 'Paid'),
    ('return_issued', 'Returned to Us'),
]

# operation: (direction, states it starts from, state it leads to, partner, journal types)
# partner: 'required' when the bordro names the partner the documents go to or come from
TR_OPERATION_RULES = {
    'receive': ('received', ('draft',), 'portfolio', 'required', ()),
    'return_customer': ('received', ('portfolio', 'unpaid'), 'returned', False, ()),
    'endorse': ('received', ('portfolio',), 'endorsed', 'required', ()),
    'send_collection': ('received', ('portfolio',), 'collection', False, ('bank',)),
    'send_collateral': ('received', ('portfolio',), 'collateral', False, ('bank',)),
    'withdraw': ('received', ('collection', 'collateral'), 'portfolio', False, ()),
    'collect_cash': ('received', ('portfolio', 'unpaid'), 'collected', False, ('cash',)),
    'collect_bank': ('received', ('portfolio', 'collection', 'collateral', 'unpaid'),
                     'collected', False, ('bank',)),
    'unpaid': ('received', ('portfolio', 'collection', 'collateral', 'endorsed'), 'unpaid',
               False, ()),
    'give': ('issued', ('draft',), 'given', 'required', ()),
    'pay': ('issued', ('given',), 'paid', False, ('bank', 'cash')),
    'return_issued': ('issued', ('given',), 'returned', False, ()),
}

# the states whose place is an account of the company's settings
TR_INTERNAL_STATES = ('portfolio', 'collection', 'collateral', 'unpaid', 'given')
TR_OPEN_STATES = ('draft', 'portfolio', 'collection', 'collateral', 'unpaid', 'given')


class CompleteTrCheque(models.Model):
    _name = 'complete.tr.cheque'
    _description = 'Cheque or note'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'due_date, id'
    _check_company_auto = True

    name = fields.Char(string='Number', required=True, tracking=True, index='trigram')
    kind = fields.Selection(
        [('cheque', 'Cheque'), ('note', 'Note')], required=True, default='cheque',
        tracking=True)
    direction = fields.Selection(
        [('received', 'Received'), ('issued', 'Issued')], required=True, default='received',
        tracking=True, help='Received from a customer, or issued by the company.')
    state = fields.Selection(
        TR_STATES, required=True, default='draft', readonly=True, copy=False, tracking=True,
        index=True)
    company_id = fields.Many2one(
        'res.company', required=True, index=True, default=lambda self: self.env.company)
    company_currency_id = fields.Many2one(related='company_id.currency_id',
                                          string='Company Currency')
    currency_id = fields.Many2one(
        'res.currency', required=True, tracking=True,
        default=lambda self: self.env.company.currency_id)
    amount = fields.Monetary(required=True, tracking=True)
    issue_date = fields.Date(help='The date written on the document (keşide tarihi).')
    due_date = fields.Date(required=True, tracking=True, index=True,
                           help='The due date (vade) of the document.')
    bank_name = fields.Char(string='Bank', help='The bank the cheque is drawn on.')
    bank_branch = fields.Char(string='Branch')
    bank_account_number = fields.Char(string='Account Number')
    payment_place = fields.Char(help='The place of payment written on the note.')
    drawer = fields.Char(help='Who wrote the document (keşideci).')
    partner_id = fields.Many2one(
        'res.partner', string='Partner', tracking=True, check_company=True,
        help='The customer it came from, or the supplier it was given to.')
    holder_partner_id = fields.Many2one(
        'res.partner', string='Endorsed To', readonly=True, copy=False, check_company=True)
    bank_journal_id = fields.Many2one(
        'account.journal', string='At Bank or Cash', readonly=True, copy=False,
        check_company=True,
        help='The bank it was handed to, or the bank or cash register that collected or '
             'paid it.')
    carrying_balance = fields.Monetary(
        currency_field='company_currency_id', readonly=True, copy=False,
        help='The value in company currency at which the document stands on the account of '
             'its state.')
    operation_ids = fields.One2many(
        'complete.tr.cheque.operation', 'document_id', string='History', readonly=True)
    bordro_ids = fields.Many2many(
        'complete.tr.cheque.bordro', 'complete_tr_cheque_bordro_rel', 'document_id',
        'bordro_id', string='Bordros', readonly=True, copy=False)
    move_count = fields.Integer(compute='_compute_move_count')
    note = fields.Text()

    _amount_positive = models.Constraint(
        'CHECK(amount > 0)', 'The amount of a cheque or note must be positive.')

    @api.depends('operation_ids.move_id', 'operation_ids.reversal_move_id')
    def _compute_move_count(self):
        for document in self:
            document.move_count = len(
                document.operation_ids.move_id | document.operation_ids.reversal_move_id)

    @api.depends('kind', 'name', 'direction')
    def _compute_display_name(self):
        labels = dict(self._fields['kind']._description_selection(self.env))
        for document in self:
            document.display_name = f"{labels.get(document.kind, '')} {document.name or ''}".strip()

    @api.onchange('direction')
    def _onchange_tr_direction(self):
        if self.direction == 'issued' and not self.drawer:
            self.drawer = self.company_id.name

    def write(self, vals):
        locked = {'kind', 'direction', 'amount', 'currency_id', 'company_id'}
        if locked & set(vals) and any(d.state != 'draft' for d in self):
            raise UserError(self.env._(
                'The kind, side, amount, currency and company of a cheque or note can change '
                'only while it is a draft.'))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _tr_unlink_only_drafts(self):
        if any(document.state != 'draft' or document.operation_ids for document in self):
            raise UserError(self.env._(
                'Only a draft cheque or note without history can be deleted.'))

    # -- operations -----------------------------------------------------------------------------

    def _tr_last_operation(self):
        self.ensure_one()
        return self.operation_ids.filtered(lambda op: not op.reversed).sorted(
            lambda op: (op.date, op.id))[-1:]

    def action_tr_operation(self):
        """Buttons of the form: a new bordro of this operation with the selected documents."""
        operation = self.env.context.get('tr_operation')
        if operation not in TR_OPERATION_RULES:
            raise UserError(self.env._('Unknown operation.'))
        companies = self.company_id
        if len(companies) > 1:
            raise UserError(self.env._('Choose documents of one company.'))
        context = {
            'default_operation': operation,
            'default_company_id': companies.id,
            'default_document_ids': [(6, 0, self.ids)],
        }
        partners = self.partner_id
        if TR_OPERATION_RULES[operation][3] and operation in ('receive', 'give') \
                and len(partners) == 1:
            context['default_partner_id'] = partners.id
        return {
            'type': 'ir.actions.act_window',
            'name': dict(TR_OPERATIONS)[operation],
            'res_model': 'complete.tr.cheque.bordro',
            'view_mode': 'form',
            'target': 'current',
            'context': context,
        }

    def action_tr_reverse_last(self):
        """Reverse the last operation of the document (its whole bordro)."""
        self.ensure_one()
        last = self._tr_last_operation()
        if not last:
            raise UserError(self.env._('%s has no operation to reverse.', self.display_name))
        return last.bordro_id.action_tr_reverse()

    def action_tr_open_moves(self):
        self.ensure_one()
        moves = self.operation_ids.move_id | self.operation_ids.reversal_move_id
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Journal Entries'),
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [('id', 'in', moves.ids)],
            'context': {'create': False},
        }


class CompleteTrChequeOperation(models.Model):
    _name = 'complete.tr.cheque.operation'
    _description = 'Operation of a cheque or note'
    _order = 'date, id'
    _check_company_auto = True

    document_id = fields.Many2one(
        'complete.tr.cheque', required=True, ondelete='cascade', index=True, readonly=True)
    bordro_id = fields.Many2one(
        'complete.tr.cheque.bordro', required=True, ondelete='restrict', index=True,
        readonly=True)
    company_id = fields.Many2one(related='document_id.company_id', store=True, index=True)
    company_currency_id = fields.Many2one(related='company_id.currency_id')
    date = fields.Date(required=True, readonly=True)
    operation = fields.Selection(TR_OPERATIONS, required=True, readonly=True)
    state_from = fields.Selection(TR_STATES, string='State Before', readonly=True)
    state_to = fields.Selection(TR_STATES, string='State After', readonly=True)
    move_id = fields.Many2one(related='bordro_id.move_id', string='Journal Entry')
    reversal_move_id = fields.Many2one(related='bordro_id.reversal_move_id',
                                       string='Reversal Entry')
    reversed = fields.Boolean(readonly=True)
    partner_id = fields.Many2one('res.partner', readonly=True)
    journal_id = fields.Many2one('account.journal', string='Bank or Cash', readonly=True)
    carrying_before = fields.Monetary(currency_field='company_currency_id', readonly=True)
    carrying_after = fields.Monetary(currency_field='company_currency_id', readonly=True)
    # what the operation changed on the document, restored by a reversal
    partner_before_id = fields.Many2one('res.partner', readonly=True)
    holder_before_id = fields.Many2one('res.partner', readonly=True)
    bank_journal_before_id = fields.Many2one('account.journal', readonly=True)
