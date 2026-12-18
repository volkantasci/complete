# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, models
from odoo.exceptions import UserError

from .common import (
    browse_partner,
    browse_session,
    check_settle_due_access,
    parse_payment_lines,
)


class AccountMove(models.Model):
    _inherit = 'account.move'

    def _settle_due_receivable_lines(self):
        self.ensure_one()
        return self.line_ids.filtered(
            lambda line: (
                line.account_id.account_type == 'asset_receivable'
                and not line.reconciled
                and line.parent_state == 'posted'
            )
        )

    def _settle_due_counterpart_moves(self, lines):
        moves = self.env['account.move']
        matched_debits = lines.matched_debit_ids
        matched_credits = lines.matched_credit_ids
        if matched_debits:
            moves |= matched_debits.debit_move_id.move_id
        if matched_credits:
            moves |= matched_credits.credit_move_id.move_id
        return moves

    def _settle_due_collect_target_moves(self, commercial):
        """Collect moves whose open customer receivable lines settle this selection."""
        visited = list(self.ids)
        selected_receivable_lines = self.line_ids.filtered(
            lambda line: (
                line.parent_state == 'posted'
                and line.account_id.account_type == 'asset_receivable'
            )
        )
        counterpart_moves = self._settle_due_counterpart_moves(selected_receivable_lines)
        for move in counterpart_moves:
            if move.id in visited:
                continue
            if move.state != 'posted':
                continue
            if move.company_id != self[:1].company_id:
                continue
            if move.move_type not in ('out_invoice', 'out_refund', 'out_receipt', 'entry'):
                continue
            own_lines = move.line_ids.filtered(
                lambda line: (
                    line.account_id.account_type == 'asset_receivable'
                    and not line.reconciled
                    and line.parent_state == 'posted'
                    and line.partner_id.commercial_partner_id == commercial
                )
            )
            if own_lines:
                visited.append(move.id)
        return self.env['account.move'].browse(visited)

    def _settle_due_target_lines(self, commercial):
        moves = self._settle_due_collect_target_moves(commercial)
        target_lines = self.env['account.move.line']
        for move in moves:
            open_lines = move._settle_due_receivable_lines()
            for line in open_lines:
                if not line.amount_residual:
                    continue
                if move.id not in self.ids:
                    if line.partner_id.commercial_partner_id != commercial:
                        continue
                    if line.balance < 0:
                        continue
                target_lines |= line
        return target_lines

    def _settle_due_line_targets(self, line, move, commercial):
        if line.partner_id.commercial_partner_id != commercial:
            return False
        if move.move_type in ('out_invoice', 'out_refund', 'out_receipt'):
            return True
        return line.balance > 0

    def _settle_due_validate(self, payment_lines_arg, partner_arg, session_arg):
        moves = self
        if not moves:
            raise UserError(_('Select at least one invoice to settle.'))
        posted = moves.filtered(lambda move: move.state == 'posted')
        if len(posted) != len(moves):
            raise UserError(_('Only posted invoices, credit notes and receipts can be settled.'))
        unsupported = moves.filtered(
            lambda move: (
                move.move_type not in ('out_invoice', 'out_refund', 'out_receipt', 'entry')
            )
        )
        if unsupported:
            raise UserError(
                _('Only customer invoices, receipts and receivable entries can be settled.')
            )
        companies = moves.company_id
        if len(companies) > 1:
            raise UserError(_('Selected documents belong to several companies.'))
        session = browse_session(self.env, session_arg)
        if companies and session.company_id != companies:
            raise UserError(_('The point of sale session belongs to another company.'))
        commercial = False
        if partner_arg is not None:
            partner = browse_partner(self.env, partner_arg)
            commercial = partner.commercial_partner_id or partner
        move_partners = moves.mapped('partner_id').filtered(
            lambda partner: partner.commercial_partner_id
        )
        if commercial:
            for move in moves.filtered(
                lambda move: move.move_type in ('out_invoice', 'out_refund', 'out_receipt')
            ):
                move_commercial = move.partner_id.commercial_partner_id
                if not move_commercial or move_commercial == commercial:
                    continue
                order_ids = move.sudo().pos_order_ids
                order_commercials = order_ids.partner_id.commercial_partner_id
                if order_commercials and commercial in order_commercials:
                    continue
                # POS session invoices in odoo may be issued to the register's
                # default customer; their transfer entry carries the customer line.
                transfer_lines = move._settle_due_counterpart_moves(move.line_ids).mapped(
                    'line_ids'
                ).filtered(
                    lambda line: (
                        line.account_id.account_type == 'asset_receivable'
                        and line.partner_id.commercial_partner_id == commercial
                    )
                )
                if transfer_lines:
                    continue
                raise UserError(_('All selected documents must belong to the same customer.'))
        else:
            commercials = move_partners.mapped('commercial_partner_id')
            if not commercials:
                candidate_lines = moves.line_ids.filtered(
                    lambda line: (
                        line.parent_state == 'posted'
                        and line.account_id.account_type == 'asset_receivable'
                        and not line.reconciled
                    )
                )
                counterpart_lines = self._settle_due_counterpart_moves(
                    moves.line_ids.filtered(
                        lambda line: line.account_id.account_type == 'asset_receivable'
                    )
                ).mapped('line_ids').filtered(
                    lambda line: (
                        line.parent_state == 'posted'
                        and line.account_id.account_type == 'asset_receivable'
                        and not line.reconciled
                    )
                )
                candidate_commercials = (
                    candidate_lines | counterpart_lines
                ).partner_id.mapped('commercial_partner_id')
                commercials = candidate_commercials
            if len(commercials) != 1:
                raise UserError(
                    _('All selected documents must belong to the same customer.')
                )
            commercial = commercials
        commercial = commercial.with_company(session.company_id)
        payments = parse_payment_lines(self.env, session, payment_lines_arg)
        if not payments:
            raise UserError(_('At least one payment line is required.'))
        return session, commercial, payments

    def settle_invoices_from_pos(self, *args, **kwargs):
        """Allocate POS payments sequentially over selected invoices and reconcile."""
        check_settle_due_access(self.env)
        payment_lines_arg = kwargs.get('payment_lines', kwargs.get('payments'))
        partner_arg = kwargs.get('partner_id', kwargs.get('partner'))
        session_arg = kwargs.get('session_id', kwargs.get('session'))
        remaining = list(args)
        if not self and remaining:
            payload = remaining.pop(0)
            if isinstance(payload, dict):
                if 'invoice_ids' in payload:
                    candidate = payload['invoice_ids']
                elif 'invoice_id' in payload:
                    candidate = [payload['invoice_id']]
                elif 'ids' in payload:
                    candidate = payload['ids']
                else:
                    candidate = []
                if payment_lines_arg is None:
                    payment_lines_arg = payload.get('payment_lines', payload.get('payments'))
                if partner_arg is None:
                    partner_arg = payload.get('partner_id', payload.get('partner'))
                if session_arg is None:
                    session_arg = payload.get('session_id', payload.get('session'))
            else:
                candidate = payload
            if isinstance(candidate, int):
                candidate = [candidate]
            if getattr(candidate, '_name', None) == 'account.move':
                self = candidate
            elif isinstance(candidate, (list, tuple)):
                self = self.env['account.move'].browse(candidate)
            else:
                raise UserError(_('Select at least one invoice to settle.'))
        if remaining and payment_lines_arg is None:
            payment_lines_arg = remaining.pop(0)
        if remaining and partner_arg is None:
            partner_arg = remaining.pop(0)
        if remaining and session_arg is None:
            session_arg = remaining.pop(0)
        if isinstance(payment_lines_arg, dict) and (
            'payment_lines' in payment_lines_arg or 'payments' in payment_lines_arg
        ):
            payload = payment_lines_arg
            payment_lines_arg = payload.get('payment_lines') or payload.get('payments')
            if partner_arg is None:
                partner_arg = payload.get('partner_id') or payload.get('partner')
                if isinstance(partner_arg, dict):
                    partner_arg = partner_arg.get('id')
            if session_arg is None:
                session_arg = payload.get('session_id') or payload.get('session')
            if session_arg in (None, False) and partner_arg in (None, False):
                session_arg = payload.get('session_id') or payload.get('session')
        if isinstance(partner_arg, dict):
            partner_arg = partner_arg.get('id')
        session, commercial, payments = self._settle_due_validate(
            payment_lines_arg, partner_arg, session_arg,
        )
        target_lines = self._settle_due_target_lines(commercial)
        if not target_lines:
            raise UserError(_('No open receivable line was found for the selected documents.'))
        account = commercial.property_account_receivable_id
        if not account:
            account = target_lines[:1].account_id
        payment_lines = self.env['account.move.line']
        total_paid = 0.0
        for entry in payments:
            payment_method = entry['payment_method'].with_company(session.company_id)
            amount = entry['amount']
            message = _('Settlement from POS session %s', session.name)
            lines = payment_method._create_payment_line(
                session, amount, account, message, commercial,
            )
            payment_lines |= lines
            total_paid += amount
        self.env.flush_all()
        debit_lines = target_lines.filtered(lambda line: line.amount_residual > 0)
        credit_lines = target_lines.filtered(lambda line: line.amount_residual < 0)
        if credit_lines:
            self._settle_due_apply_credits(debit_lines, credit_lines)
            debit_lines = self.env['account.move.line'].browse(debit_lines.ids)
            debit_lines = debit_lines.filtered(
                lambda line: (not line.reconciled) and abs(line.amount_residual) > 0.0001
            )
        self._settle_due_apply_credits(debit_lines, payment_lines)
        if session.bank_statement_id:
            session.bank_statement_id._compute_balance_end_real()
        self.env.flush_all()
        self.env['res.partner'].invalidate_model(
            [
                'total_due', 'total_overdue', 'total_all_due',
                'total_all_due_abs', 'total_all_overdue', 'invoices_amount_due',
            ],
            flush=False,
        )
        return {
            'reconciled_invoice_ids': self.ids,
            'target_line_ids': target_lines.ids,
            'payment_line_ids': payment_lines.ids,
            'amount': session.currency_id.round(total_paid),
        }

    def _settle_due_apply_credits(self, debit_lines, credit_lines):
        """Sequentially consume positive receivable lines with credit lines."""
        if not debit_lines or not credit_lines:
            return
        LineModel = self.env['account.move.line']
        debit_ids = list(debit_lines.ids)
        credit_ids = list(credit_lines.ids)
        debit_index = 0
        credit_index = 0
        while debit_index < len(debit_ids) and credit_index < len(credit_ids):
            debit_line = LineModel.browse(debit_ids[debit_index])
            credit_line = LineModel.browse(credit_ids[credit_index])
            if not debit_line.exists() or debit_line.reconciled:
                debit_index += 1
                continue
            if not credit_line.exists() or credit_line.reconciled:
                credit_index += 1
                continue
            debit_residual = debit_line.amount_residual
            credit_residual = credit_line.amount_residual
            if abs(debit_residual) <= 0.0001:
                debit_index += 1
                continue
            if abs(credit_residual) <= 0.0001:
                credit_index += 1
                continue
            (debit_line | credit_line).with_context(
                skip_invoice_sync=True,
            ).reconcile()
            self.env.flush_all()
            self.env.invalidate_all(flush=False)
            debit_line = LineModel.browse(debit_ids[debit_index])
            credit_line = LineModel.browse(credit_ids[credit_index])
            new_debit_residual = debit_line.amount_residual
            new_credit_residual = credit_line.amount_residual
            if abs(new_debit_residual) <= 0.0001 or debit_line.reconciled:
                debit_index += 1
            else:
                if abs(new_debit_residual) >= abs(debit_residual) - 0.0001:
                    # Partial reconciliation did not reduce the debit; avoid looping.
                    debit_index += 1
                    continue
            if (
                abs(new_credit_residual) <= 0.0001
                or credit_line.reconciled
                or abs(new_credit_residual) >= abs(credit_residual) - 0.0001
            ):
                credit_index += 1