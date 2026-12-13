# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models
from odoo.tools import float_compare

_RELEASE_STATES = [
    ('yes', 'Yes'),
    ('no', 'No'),
    ('exception', 'Exception'),
]


class AccountMove(models.Model):
    _inherit = 'account.move'

    release_to_pay = fields.Selection(
        selection=_RELEASE_STATES,
        string='Release to Pay',
        compute='_compute_release_to_pay',
        store=True,
        copy=False,
    )
    release_to_pay_manual = fields.Selection(
        selection=_RELEASE_STATES,
        string='Should Be Paid',
        compute='_compute_release_to_pay_manual',
        store=True,
        readonly=False,
        copy=False,
    )
    force_release_to_pay = fields.Boolean(
        string='Force Status',
        default=False,
        copy=False,
    )

    @api.depends(
        'move_type',
        'payment_state',
        'force_release_to_pay',
        'release_to_pay_manual',
        'invoice_line_ids.can_be_paid',
        'invoice_line_ids.display_type',
    )
    def _compute_release_to_pay(self):
        for move in self:
            if move.force_release_to_pay and move.release_to_pay_manual:
                move.release_to_pay = move.release_to_pay_manual
                continue
            if move.move_type not in ('in_invoice', 'in_refund', 'in_receipt') \
                    or move.payment_state in ('paid', 'in_payment'):
                move.release_to_pay = 'no'
                continue
            product_lines = move.invoice_line_ids.filtered(
                lambda line: line.display_type == 'product')
            if not product_lines:
                move.release_to_pay = 'exception'
            else:
                statuses = set(product_lines.mapped('can_be_paid'))
                if statuses == set(('yes',)):
                    move.release_to_pay = 'yes'
                elif statuses == set(('no',)):
                    move.release_to_pay = 'no'
                else:
                    move.release_to_pay = 'exception'

    @api.depends('release_to_pay', 'payment_state', 'force_release_to_pay')
    def _compute_release_to_pay_manual(self):
        for move in self:
            if not move.force_release_to_pay and move.payment_state not in ('paid', 'in_payment'):
                move.release_to_pay_manual = move.release_to_pay

    @api.onchange('release_to_pay_manual')
    def _onchange_release_to_pay_manual(self):
        for move in self:
            move.force_release_to_pay = (move.release_to_pay_manual != move.release_to_pay)

    def init(self):
        super().init()
        self.env.cr.execute(
            "UPDATE account_move SET release_to_pay = 'exception' "
            "WHERE release_to_pay IS NULL")


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    can_be_paid = fields.Selection(
        selection=_RELEASE_STATES,
        string='Can Be Paid',
        compute='_compute_can_be_paid',
        store=True,
        copy=False,
    )

    @api.depends(
        'purchase_line_id.product_qty',
        'purchase_line_id.qty_received',
        'purchase_line_id.qty_invoiced',
        'purchase_line_id.price_unit',
        'purchase_line_id.currency_id',
        'price_unit',
        'currency_id',
        'quantity',
        'move_id.move_type',
        'move_id.state',
        'move_id.date',
    )
    def _compute_can_be_paid(self):
        for line in self:
            line.can_be_paid = line._can_be_paid()

    def _can_be_paid(self):
        self.ensure_one()
        po_line = self.purchase_line_id
        if not po_line:
            return 'exception'
        if po_line.product_id.purchase_method == 'purchase':
            return self._can_be_paid_ordered_qty()
        return self._can_be_paid_received_qty()

    def _get_converted_po_price(self, po_line):
        self.ensure_one()
        date = self.move_id.date or fields.Date.context_today(self)
        return po_line.currency_id._convert(
            po_line.price_unit, self.currency_id, self.company_id, date)

    def _prices_match(self, po_line):
        self.ensure_one()
        converted_price = self._get_converted_po_price(po_line)
        precision_digits = self.env['decimal.precision'].precision_get('Product Price')
        return (
            float_compare(self.price_unit, converted_price, precision_digits=precision_digits) == 0
        )

    def _can_be_paid_ordered_qty(self):
        self.ensure_one()
        po_line = self.purchase_line_id
        precision_digits = self.env['decimal.precision'].precision_get('Product Unit')
        ordered_qty = po_line.product_qty
        if not ordered_qty:
            return 'no'
        if (
            float_compare(po_line.qty_invoiced, ordered_qty, precision_digits=precision_digits) <= 0
            and self._prices_match(po_line)
        ):
            return 'yes'
        return 'exception'

    def _can_be_paid_received_qty(self):
        self.ensure_one()
        po_line = self.purchase_line_id
        prec = self.env['decimal.precision'].precision_get('Product Unit')
        received_qty = po_line.qty_received
        if not received_qty:
            return 'no'
        if (
            float_compare(po_line.qty_invoiced, received_qty, precision_digits=prec) <= 0
            and self._prices_match(po_line)
        ):
            return 'yes'
        return 'exception'

    def init(self):
        super().init()
        self.env.cr.execute(
            "UPDATE account_move_line SET can_be_paid = 'exception' "
            "WHERE can_be_paid IS NULL")
