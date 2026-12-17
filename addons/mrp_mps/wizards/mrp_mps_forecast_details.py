# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Actual replenishment drill-down dialog for one MPS period."""
from odoo import _, api, fields, models


class MpsForecastDetailsWizard(models.TransientModel):
    _name = 'mrp.mps.forecast.details'
    _description = 'Actual Replenishment Drill-down'

    name = fields.Char(string='Title', default='Actual Replenishment')
    move_ids = fields.Many2many(
        comodel_name='stock.move',
        string='Incoming Moves',
        readonly=True,
    )
    purchase_order_line_ids = fields.Many2many(
        comodel_name='purchase.order.line',
        string='Request for Quotation Lines',
        readonly=True,
    )
    rfq_qty = fields.Integer(string='RFQ Units', compute='_compute_quantities')
    moves_qty = fields.Integer(
        string='Receipt Units', compute='_compute_quantities'
    )
    manufacture_qty = fields.Integer(
        string='Manufacturing Units', compute='_compute_quantities'
    )
    total_qty = fields.Integer(string='Total Units', compute='_compute_quantities')
    rfq_count = fields.Integer(string='RFQ Count', compute='_compute_quantities')
    moves_count = fields.Integer(
        string='Receipt Count', compute='_compute_quantities'
    )
    manufacture_count = fields.Integer(
        string='Manufacturing Count', compute='_compute_quantities'
    )
    rfq_string = fields.Char(string='RFQ Label', compute='_compute_quantities')
    moves_string = fields.Char(
        string='Receipt Label', compute='_compute_quantities'
    )
    manufacture_string = fields.Char(
        string='Manufacturing Label', compute='_compute_quantities'
    )

    def _move_qty_in_product_uom(self, move):
        return move.uom_id._compute_quantity(
            move.product_uom_qty, move.product_id.uom_id
        )

    def _split_moves(self):
        self.ensure_one()
        manufacture_moves = self.env['stock.move']
        receipt_moves = self.env['stock.move']
        for move in self.move_ids:
            source_usage = move.location_id.usage
            if source_usage == 'production' or move.production_id:
                manufacture_moves |= move
            elif source_usage in ('supplier', 'transit'):
                receipt_moves |= move
        return manufacture_moves, receipt_moves

    @api.depends('move_ids', 'purchase_order_line_ids')
    def _compute_quantities(self):
        for wizard in self:
            manufacture_moves, receipt_moves = wizard._split_moves()
            rfq_total = sum(
                line.uom_id._compute_quantity(
                    line.product_uom_qty, line.product_id.uom_id
                )
                for line in wizard.purchase_order_line_ids
            )
            rfq_qty = int(round(rfq_total))
            receipt_total = sum(
                wizard._move_qty_in_product_uom(move)
                for move in receipt_moves
            )
            moves_qty = int(round(receipt_total))
            manufacture_total = sum(
                wizard._move_qty_in_product_uom(move)
                for move in manufacture_moves
            )
            manufacture_qty = int(round(manufacture_total))
            rfq_count = len(wizard.purchase_order_line_ids.mapped('order_id'))
            moves_count = (
                len(receipt_moves.mapped('picking_id')) or len(receipt_moves)
            )
            manufacture_count = (
                len(manufacture_moves.mapped('production_id'))
                or len(manufacture_moves)
            )
            wizard.rfq_qty = rfq_qty
            wizard.moves_qty = moves_qty
            wizard.manufacture_qty = manufacture_qty
            wizard.total_qty = rfq_qty + moves_qty + manufacture_qty
            wizard.rfq_count = rfq_count
            wizard.moves_count = moves_count
            wizard.manufacture_count = manufacture_count
            wizard.rfq_string = wizard._label(
                rfq_count, rfq_qty, 'Requests for quotation'
            )
            wizard.moves_string = wizard._label(
                moves_count, moves_qty, 'Receipts'
            )
            wizard.manufacture_string = wizard._label(
                manufacture_count, manufacture_qty, 'Manufacturing Orders'
            )

    def _label(self, count, qty, base_label):
        if qty > 0:
            return _(
                '%(count)s %(label)s (%(qty)s Units)'
            ) % {'count': count, 'label': base_label, 'qty': qty}
        return _(base_label)

    def action_open_rfq_details(self):
        self.ensure_one()
        order_ids = self.purchase_order_line_ids.mapped('order_id').ids
        return self._window_action(
            _('Requests for Quotation'), 'purchase.order', order_ids
        )

    def action_open_mo_details(self):
        self.ensure_one()
        manufacture_moves, _receipts = self._split_moves()
        production_ids = manufacture_moves.mapped('production_id').ids
        return self._window_action(
            _('Manufacturing Orders'), 'mrp.production', production_ids
        )

    def action_open_incoming_moves_details(self):
        self.ensure_one()
        _manufacture, receipt_moves = self._split_moves()
        picking_ids = receipt_moves.mapped('picking_id').ids
        return self._window_action(
            _('Receipts'), 'stock.picking', picking_ids
        )

    def _window_action(self, title, model_name, record_ids):
        return {
            'type': 'ir.actions.act_window',
            'name': title,
            'res_model': model_name,
            'view_mode': 'list,form',
            'domain': [('id', 'in', record_ids)],
            'target': 'current',
        }

    def action_close(self):
        return {'type': 'ir.actions.act_window_close'}