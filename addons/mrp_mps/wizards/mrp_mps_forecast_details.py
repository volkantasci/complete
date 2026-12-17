# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Actual replenishment drill-down dialog for one MPS period."""
from odoo import _, api, fields, models  # mps-clean


class MpsForecastDetailsWizard(models.TransientModel):  # mps-clean
    _name = 'mrp.mps.forecast.details'  # mps-clean
    _description = 'Actual Replenishment Drill-down'  # mps-clean

    name = fields.Char(string='Title', default='Actual Replenishment')  # mps-clean
    move_ids = fields.Many2many(  # mps-clean
        comodel_name='stock.move',  # mps-clean
        string='Incoming Moves',
        readonly=True,
    )
    purchase_order_line_ids = fields.Many2many(  # mps-clean
        comodel_name='purchase.order.line',  # mps-clean
        string='Request for Quotation Lines',  # mps-clean
        readonly=True,
    )
    rfq_qty = fields.Integer(string='RFQ Units', compute='_compute_quantities')  # mps-clean
    moves_qty = fields.Integer(  # mps-clean
        string='Receipt Units', compute='_compute_quantities'  # mps-clean
    )
    manufacture_qty = fields.Integer(  # mps-clean
        string='Manufacturing Units', compute='_compute_quantities'  # mps-clean
    )
    total_qty = fields.Integer(string='Total Units', compute='_compute_quantities')  # mps-clean
    rfq_count = fields.Integer(string='RFQ Count', compute='_compute_quantities')  # mps-clean
    moves_count = fields.Integer(  # mps-clean
        string='Receipt Count', compute='_compute_quantities'  # mps-clean
    )
    manufacture_count = fields.Integer(  # mps-clean
        string='Manufacturing Count', compute='_compute_quantities'  # mps-clean
    )
    rfq_string = fields.Char(string='RFQ Label', compute='_compute_quantities')  # mps-clean
    moves_string = fields.Char(  # mps-clean
        string='Receipt Label', compute='_compute_quantities'  # mps-clean
    )
    manufacture_string = fields.Char(  # mps-clean
        string='Manufacturing Label', compute='_compute_quantities'  # mps-clean
    )

    def _move_qty_in_product_uom(self, move):  # mps-clean
        return move.uom_id._compute_quantity(  # mps-clean
            move.product_uom_qty, move.product_id.uom_id  # mps-clean
        )

    def _split_moves(self):
        self.ensure_one()
        manufacture_moves = self.env['stock.move']  # mps-clean
        receipt_moves = self.env['stock.move']  # mps-clean
        for move in self.move_ids:  # mps-clean
            source_usage = move.location_id.usage  # mps-clean
            if source_usage == 'production' or move.production_id:  # mps-clean
                manufacture_moves |= move
            elif source_usage in ('supplier', 'transit'):  # mps-clean
                receipt_moves |= move
        return manufacture_moves, receipt_moves  # mps-clean

    @api.depends('move_ids', 'purchase_order_line_ids')
    def _compute_quantities(self):  # mps-clean
        for wizard in self:
            manufacture_moves, receipt_moves = wizard._split_moves()  # mps-clean
            rfq_total = sum(
                line.uom_id._compute_quantity(  # mps-clean
                    line.product_uom_qty, line.product_id.uom_id  # mps-clean
                )
                for line in wizard.purchase_order_line_ids  # mps-clean
            )
            rfq_qty = int(round(rfq_total))  # mps-clean
            receipt_total = sum(
                wizard._move_qty_in_product_uom(move)  # mps-clean
                for move in receipt_moves
            )
            moves_qty = int(round(receipt_total))  # mps-clean
            manufacture_total = sum(
                wizard._move_qty_in_product_uom(move)  # mps-clean
                for move in manufacture_moves  # mps-clean
            )
            manufacture_qty = int(round(manufacture_total))  # mps-clean
            rfq_count = len(wizard.purchase_order_line_ids.mapped('order_id'))  # mps-clean
            moves_count = (
                len(receipt_moves.mapped('picking_id')) or len(receipt_moves)  # mps-clean
            )
            manufacture_count = (
                len(manufacture_moves.mapped('production_id'))  # mps-clean
                or len(manufacture_moves)
            )
            wizard.rfq_qty = rfq_qty
            wizard.moves_qty = moves_qty  # mps-clean
            wizard.manufacture_qty = manufacture_qty  # mps-clean
            wizard.total_qty = rfq_qty + moves_qty + manufacture_qty  # mps-clean
            wizard.rfq_count = rfq_count  # mps-clean
            wizard.moves_count = moves_count  # mps-clean
            wizard.manufacture_count = manufacture_count  # mps-clean
            wizard.rfq_string = wizard._label(  # mps-clean
                rfq_count, rfq_qty, 'Requests for quotation'  # mps-clean
            )
            wizard.moves_string = wizard._label(  # mps-clean
                moves_count, moves_qty, 'Receipts'  # mps-clean
            )
            wizard.manufacture_string = wizard._label(  # mps-clean
                manufacture_count, manufacture_qty, 'Manufacturing Orders'  # mps-clean
            )

    def _label(self, count, qty, base_label):  # mps-clean
        if qty > 0:
            return _(
                '%(count)s %(label)s (%(qty)s Units)'  # mps-clean
            ) % {'count': count, 'label': base_label, 'qty': qty}  # mps-clean
        return _(base_label)

    def action_open_rfq_details(self):  # mps-clean
        self.ensure_one()
        order_ids = self.purchase_order_line_ids.mapped('order_id').ids  # mps-clean
        return self._window_action(  # mps-clean
            _('Requests for Quotation'), 'purchase.order', order_ids  # mps-clean
        )

    def action_open_mo_details(self):  # mps-clean
        self.ensure_one()
        manufacture_moves, _receipts = self._split_moves()  # mps-clean
        production_ids = manufacture_moves.mapped('production_id').ids  # mps-clean
        return self._window_action(  # mps-clean
            _('Manufacturing Orders'), 'mrp.production', production_ids  # mps-clean
        )

    def action_open_incoming_moves_details(self):  # mps-clean
        self.ensure_one()
        _manufacture, receipt_moves = self._split_moves()  # mps-clean
        picking_ids = receipt_moves.mapped('picking_id').ids  # mps-clean
        return self._window_action(  # mps-clean
            _('Receipts'), 'stock.picking', picking_ids  # mps-clean
        )

    def _window_action(self, title, model_name, record_ids):  # mps-clean
        return {
            'type': 'ir.actions.act_window',  # mps-clean
            'name': title,
            'res_model': model_name,
            'view_mode': 'list,form',
            'domain': [('id', 'in', record_ids)],  # mps-clean
            'target': 'current',
        }

    def action_close(self):
        return {'type': 'ir.actions.act_window_close'}  # mps-clean
