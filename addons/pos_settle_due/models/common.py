# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _
from odoo.exceptions import AccessError, UserError

ACCOUNTING_GROUPS = ('account.group_account_readonly', 'account.group_account_invoice')
SETTLE_DUE_GROUPS = 'account.group_account_readonly,account.group_account_invoice'


def user_has_settle_due_access(env):
    user = env.user
    return any(user.has_group(group) for group in ACCOUNTING_GROUPS)


def check_settle_due_access(env):
    if not user_has_settle_due_access(env):
        raise AccessError(
            _('Accounting Read-Only or Billing rights are required for this operation.'),
        )


def browse_session(env, session_arg):
    if isinstance(session_arg, str) and session_arg.isdigit():
        session_arg = int(session_arg)
    if isinstance(session_arg, int):
        session = env['pos.session'].browse(session_arg)
    elif isinstance(session_arg, dict):
        ref = session_arg.get('session_id') or session_arg.get('id')
        session = env['pos.session'].browse(ref) if isinstance(ref, int) else ref
    else:
        session = session_arg
    if not session or not getattr(session, '_name', False) or session._name != 'pos.session':
        raise UserError(_('An open point of sale session is required.'))
    if not session.exists():
        raise UserError(_('The point of sale session no longer exists.'))
    if session.state not in ('opening_control', 'opened'):
        raise UserError(_('The point of sale session must be open.'))
    return session


def browse_partner(env, partner_arg):
    if isinstance(partner_arg, int):
        partner = env['res.partner'].browse(partner_arg)
    elif isinstance(partner_arg, dict):
        ref = partner_arg.get('partner_id') or partner_arg.get('id')
        if isinstance(ref, dict):
            ref = ref.get('id')
        partner = env['res.partner'].browse(ref) if isinstance(ref, int) else ref
    else:
        partner = partner_arg
    if not partner or not getattr(partner, '_name', False) or partner._name != 'res.partner':
        raise UserError(_('A customer is required for this operation.'))
    if not partner.exists():
        raise UserError(_('The customer no longer exists.'))
    return partner


def _payment_method_id(value):
    if isinstance(value, dict):
        value = value.get('id') or value.get('res_id')
    if hasattr(value, 'id'):
        return value.id
    return value


def _payment_amount(value):
    try:
        return float(value or 0.0)
    except (TypeError, ValueError) as error:
        raise UserError(_('The payment amount is invalid.')) from error


def parse_payment_lines(env, session, payment_lines):
    if payment_lines is None:
        return []
    if hasattr(payment_lines, '_name') and payment_lines._name == 'pos.payment':
        entries = [
            {'payment_method_id': payment.payment_method_id.id, 'amount': payment.amount}
            for payment in payment_lines
        ]
    elif isinstance(payment_lines, dict):
        if 'payment_lines' in payment_lines or 'payments' in payment_lines:
            return parse_payment_lines(
                env, session, payment_lines.get('payment_lines') or payment_lines.get('payments'),
            )
        entries = [payment_lines]
    elif isinstance(payment_lines, (list, tuple)):
        entries = list(payment_lines)
    else:
        raise UserError(_('Payment lines are required.'))

    parsed = []
    for entry in entries:
        if hasattr(entry, '_name') and entry._name == 'pos.payment':
            method_ref = entry.payment_method_id.id
            amount = entry.amount
        elif isinstance(entry, dict):
            method_ref = (
                entry.get('payment_method_id')
                or entry.get('pos_payment_method_id')
                or entry.get('payment_method')
                or entry.get('method_id')
                or entry.get('method')
            )
            amount = entry.get('amount', entry.get('amount_paid', entry.get('value', 0.0)))
        elif isinstance(entry, (list, tuple)) and len(entry) == 2:
            method_ref, amount = entry
        else:
            raise UserError(_('Each payment line needs a payment method and an amount.'))

        method_id = _payment_method_id(method_ref)
        if not method_id:
            raise UserError(_('A payment method is required for each payment line.'))
        if isinstance(method_id, str) and method_id.isdigit():
            method_id = int(method_id)
        payment_method = env['pos.payment.method'].browse(method_id)
        if not payment_method.exists():
            raise UserError(_('The selected payment method does not exist.'))
        if payment_method.company_id and payment_method.company_id != session.company_id:
            raise UserError(_('The payment method belongs to another company.'))
        if payment_method not in session.config_id.payment_method_ids:
            raise UserError(
                _('The payment method %s is not configured on this point of sale.',
                  payment_method.display_name),
            )
        if payment_method.type == 'pay_later':
            raise UserError(_('Pay Later cannot be used for customer settlement or deposit.'))
        if payment_method.type not in ('cash', 'bank'):
            raise UserError(
                _('Only cash and bank payment methods can be used for customer settlement.')
            )
        amount = _payment_amount(amount)
        amount = session.currency_id.round(amount)
        if amount <= 0:
            raise UserError(_('Payment amounts must be greater than zero.'))
        if any(item['payment_method'] == payment_method for item in parsed):
            # Keep one entry per method; merging avoids several small payment lines.
            for item in parsed:
                if item['payment_method'] == payment_method:
                    item['amount'] = session.currency_id.round(item['amount'] + amount)
                    break
        else:
            parsed.append({'payment_method': payment_method, 'amount': amount})
    return parsed