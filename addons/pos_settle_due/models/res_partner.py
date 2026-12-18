# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .common import (
    SETTLE_DUE_GROUPS,
    browse_partner,
    browse_session,
    check_settle_due_access,
    parse_payment_lines,
    user_has_settle_due_access,
)

MONETARY_DUE_FIELDS = (
    'total_due',
    'total_overdue',
    'total_all_due',
    'total_all_due_abs',
    'total_all_overdue',
)


class ResPartner(models.Model):
    _inherit = 'res.partner'

    invoices_amount_due = fields.Float(
        string='Invoiced Amount Due',
        compute='_compute_invoices_amount_due',
        groups=SETTLE_DUE_GROUPS,
    )
    total_due = fields.Monetary(
        string='Total Due',
        compute='_compute_total_due',
        currency_field='currency_id',
        groups=SETTLE_DUE_GROUPS,
    )
    total_overdue = fields.Monetary(
        string='Total Overdue',
        compute='_compute_total_due',
        currency_field='currency_id',
        groups=SETTLE_DUE_GROUPS,
    )
    total_all_due = fields.Monetary(
        string='Total All Due',
        compute='_compute_total_due',
        currency_field='currency_id',
        groups=SETTLE_DUE_GROUPS,
    )
    total_all_due_abs = fields.Monetary(
        string='Total All Due (Absolute)',
        compute='_compute_total_due',
        currency_field='currency_id',
        groups=SETTLE_DUE_GROUPS,
    )
    total_all_overdue = fields.Monetary(
        string='Total All Overdue',
        compute='_compute_total_due',
        currency_field='currency_id',
        groups=SETTLE_DUE_GROUPS,
    )

    def _get_allowed_company_ids(self):
        companies = self.env.companies
        if not companies:
            companies = self.env.company
        return companies.ids

    def _get_commercial_ids(self):
        return self.mapped('commercial_partner_id').ids

    @api.depends_context('company')
    def _compute_invoices_amount_due(self):
        commercial_ids = self._get_commercial_ids()
        company_ids = self._get_allowed_company_ids()
        totals = {}
        if commercial_ids and company_ids:
            domain = [
                ('state', '=', 'posted'),
                ('move_type', 'in', ('out_invoice', 'out_refund', 'out_receipt')),
                ('payment_state', 'in', ('not_paid', 'partial')),
                ('company_id', 'in', company_ids),
                ('commercial_partner_id', 'in', commercial_ids),
            ]
            groups = self.env['account.move']._read_group(
                domain, ['commercial_partner_id'], ['amount_residual_signed:sum'],
            )
            for commercial_partner, amount in groups:
                totals[commercial_partner.id] = amount or 0.0
        for partner in self:
            partner.invoices_amount_due = totals.get(partner.commercial_partner_id.id, 0.0)

    @api.depends_context('company')
    def _compute_total_due(self):
        commercial_ids = self._get_commercial_ids()
        company_ids = self._get_allowed_company_ids()
        receivable = {}
        payable = {}
        receivable_overdue = {}
        payable_overdue = {}
        today = fields.Date.context_today(self)
        if commercial_ids and company_ids:
            lines = self.env['account.move.line'].search_fetch(
                [
                    ('parent_state', '=', 'posted'),
                    ('reconciled', '=', False),
                    ('account_id.account_type', 'in', ('asset_receivable', 'liability_payable')),
                    ('partner_id.commercial_partner_id', 'in', commercial_ids),
                    ('company_id', 'in', company_ids),
                ],
                ['partner_id', 'account_id', 'amount_residual', 'date_maturity',
                 'move_id', 'date'],
            )
            for line in lines:
                commercial_id = line.partner_id.commercial_partner_id.id
                if not commercial_id:
                    continue
                amount = line.amount_residual or 0.0
                is_receivable = line.account_id.account_type == 'asset_receivable'
                due_date = line.date_maturity or line.move_id.invoice_date_due or line.date
                is_overdue = bool(due_date and due_date < today)
                if is_receivable:
                    receivable[commercial_id] = receivable.get(commercial_id, 0.0) + amount
                    if is_overdue:
                        receivable_overdue[commercial_id] = (
                            receivable_overdue.get(commercial_id, 0.0) + amount
                        )
                else:
                    payable[commercial_id] = payable.get(commercial_id, 0.0) + amount
                    if is_overdue:
                        payable_overdue[commercial_id] = (
                            payable_overdue.get(commercial_id, 0.0) + amount
                        )
        for partner in self:
            commercial_id = partner.commercial_partner_id.id
            rec = receivable.get(commercial_id, 0.0)
            pay = payable.get(commercial_id, 0.0)
            all_due = rec + pay
            partner.total_due = rec
            partner.total_overdue = receivable_overdue.get(commercial_id, 0.0)
            partner.total_all_due = all_due
            partner.total_all_due_abs = abs(all_due)
            partner.total_all_overdue = (
                receivable_overdue.get(commercial_id, 0.0)
                + payable_overdue.get(commercial_id, 0.0)
            )

    @api.model
    def _load_pos_data_fields(self, config):
        result = list(super()._load_pos_data_fields(config) or [])
        if not user_has_settle_due_access(self.env):
            return result
        extra_fields = [
            'credit_limit',
            'use_partner_credit_limit',
            'show_credit_limit',
            'commercial_partner_id',
            'invoices_amount_due',
            *MONETARY_DUE_FIELDS,
        ]
        for field_name in extra_fields:
            if field_name not in result:
                result.append(field_name)
        return result

    def _convert_due_amounts_to_config_currency(self, payload, config):
        if not payload or not config or not config.currency_id:
            return payload
        company = config.company_id or self.env.company
        source = company.currency_id
        target = config.currency_id
        if source == target:
            return payload
        date = fields.Date.context_today(self)
        for field_name in (*MONETARY_DUE_FIELDS, 'invoices_amount_due', 'credit_limit'):
            if payload.get(field_name):
                payload[field_name] = source._convert(
                    payload[field_name], target, company, date,
                )
        return payload

    @api.model
    def _load_pos_data_read(self, records, config):
        if user_has_settle_due_access(self.env):
            self.env['res.partner'].invalidate_model(
                [*MONETARY_DUE_FIELDS, 'invoices_amount_due'], flush=False,
            )
        read_records = super()._load_pos_data_read(records, config)
        if not read_records or not user_has_settle_due_access(self.env):
            return read_records
        for record in read_records:
            self._convert_due_amounts_to_config_currency(record, config)
        return read_records

    def _get_total_due_payload(self, config=None):
        self.ensure_one()
        self.env['res.partner'].invalidate_model(
            [*MONETARY_DUE_FIELDS, 'invoices_amount_due'], flush=False,
        )
        company = config.company_id if config else self.env.company
        partner = self.with_company(company)
        due_fields = [
            'total_due', 'total_overdue', 'total_all_due', 'total_all_due_abs',
            'total_all_overdue', 'invoices_amount_due', 'credit_limit',
            'use_partner_credit_limit', 'show_credit_limit', 'commercial_partner_id',
        ]
        values = partner.read(due_fields)[0]
        values.pop('id', None)
        if 'commercial_partner_id' in values and values['commercial_partner_id']:
            values['commercial_partner_id'] = values['commercial_partner_id'][0]
        if config:
            self._convert_due_amounts_to_config_currency(values, config)
        return values

    @staticmethod
    def _is_session_arg(value):
        if isinstance(value, dict):
            return 'session_id' in value or 'session' in value
        if getattr(value, '_name', None) == 'pos.session':
            return True
        return isinstance(value, (int, str)) and not isinstance(value, bool)

    def get_total_due(self, *args, **kwargs):
        """Return refreshed receivable balances, converted to the register currency."""
        check_settle_due_access(self.env)
        config_arg = kwargs.get('config_id', kwargs.get('pos_config_id', kwargs.get('config')))
        remaining = list(args)
        if not self:
            partner_ids = kwargs.get('partner_ids')
            if partner_ids is None and 'partner_id' in kwargs:
                partner_ids = [kwargs['partner_id']]
            if partner_ids is not None:
                if isinstance(partner_ids, int):
                    partner_ids = [partner_ids]
                self = self.env['res.partner'].browse(partner_ids)
            elif remaining:
                candidate = remaining.pop(0)
                if isinstance(candidate, dict) and 'partner_id' in candidate:
                    config_arg = config_arg or candidate.get('config_id')
                    candidate = candidate.get('partner_id')
                if getattr(candidate, '_name', None) == 'res.partner':
                    self = candidate
                elif isinstance(candidate, (list, tuple)):
                    self = self.env['res.partner'].browse(candidate)
                elif isinstance(candidate, int):
                    self = self.env['res.partner'].browse(candidate)
                else:
                    raise UserError(_('At least one customer is required.'))
        if remaining:
            candidate = remaining.pop(0)
            if isinstance(candidate, dict) and 'id' in candidate:
                candidate = candidate['id']
            config_arg = candidate if config_arg is None else config_arg
        config = False
        if config_arg is not None and config_arg is not False:
            if isinstance(config_arg, int):
                config = self.env['pos.config'].browse(config_arg)
            elif isinstance(config_arg, dict):
                config = self.env['pos.config'].browse(config_arg.get('id'))
            else:
                config = config_arg
        if not self:
            raise UserError(_('At least one customer is required.'))
        if len(self) == 1:
            return self._get_total_due_payload(config or None)
        return {partner.id: partner._get_total_due_payload(config or None) for partner in self}

    def deposit_money_from_pos(self, *args, **kwargs):
        """Post POS payment lines on the customer receivable account as a deposit."""
        check_settle_due_access(self.env)
        payment_lines = kwargs.get('payment_lines', kwargs.get('payments'))
        session_arg = kwargs.get('session_id', kwargs.get('session'))
        remaining = list(args)
        partner = self if self else None
        if not self and remaining:
            candidate = remaining[0]
            if isinstance(candidate, int) and not isinstance(candidate, bool):
                partner = self.env['res.partner'].browse(candidate)
                remaining = remaining[1:]
            elif getattr(candidate, '_name', None) == 'res.partner':
                partner = candidate
                remaining = remaining[1:]
            elif isinstance(candidate, (list, tuple)) and all(
                isinstance(item, int) for item in candidate
            ):
                partner = self.env['res.partner'].browse(candidate)
                remaining = remaining[1:]
            elif isinstance(candidate, dict) and (
                'partner_id' in candidate or 'payments' in candidate
                or 'payment_lines' in candidate or 'session_id' in candidate
            ):
                payload = remaining.pop(0)
                if payload.get('partner_id') is not None:
                    partner = browse_partner(self.env, payload['partner_id'])
                if payment_lines is None:
                    payment_lines = payload.get('payment_lines') or payload.get('payments')
                if session_arg is None:
                    session_arg = payload.get('session_id') or payload.get('session')
        if remaining:
            candidate = remaining.pop(0)
            if payment_lines is None and not self._is_session_arg(candidate):
                payment_lines = candidate
            elif session_arg is None:
                session_arg = candidate
            elif payment_lines is None:
                payment_lines = candidate
        if remaining and session_arg is None:
            session_arg = remaining.pop(0)
        if isinstance(payment_lines, dict) and (
            'payment_lines' in payment_lines or 'payments' in payment_lines
        ):
            if session_arg is None:
                session_arg = payment_lines.get('session_id') or payment_lines.get('session')
            payment_lines = payment_lines.get('payment_lines') or payment_lines.get('payments')
        if partner is None:
            partner_arg = kwargs.get('partner_id', kwargs.get('partner'))
            if partner_arg is not None:
                partner = browse_partner(self.env, partner_arg)
            else:
                raise UserError(_('A customer is required for a deposit.'))
        partner.ensure_one()
        session = browse_session(self.env, session_arg)
        payments = parse_payment_lines(self.env, session, payment_lines)
        if not payments:
            raise UserError(_('A positive deposit amount is required.'))
        commercial = partner.commercial_partner_id or partner
        commercial = commercial.with_company(session.company_id)
        account = commercial.property_account_receivable_id or session._get_receivable_account()
        created_lines = self.env['account.move.line']
        total = 0.0
        for entry in payments:
            payment_method = entry['payment_method'].with_company(session.company_id)
            amount = entry['amount']
            message = _('Customer deposit from POS session %s', session.name)
            lines = payment_method._create_payment_line(
                session, amount, account, message, commercial,
            )
            created_lines |= lines
            total += amount
        if session.bank_statement_id:
            session.bank_statement_id._compute_balance_end_real()
        self.env.flush_all()
        self.env['res.partner'].invalidate_model(
            [*MONETARY_DUE_FIELDS, 'invoices_amount_due'], flush=False,
        )
        return {
            'partner_id': partner.id,
            'commercial_partner_id': commercial.id,
            'session_id': session.id,
            'amount': session.currency_id.round(total),
            'payment_line_ids': created_lines.ids,
        }