# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Accrual entries of a purchase order.

The lines hold their accrual entries in accrual_move_ids. The smart button
counts the accrual entries still active on the order and opens them in the
accounting accrual list view (account_reports.AccrualListView).
"""

from odoo import api, fields, models


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    accrual_move_count = fields.Integer(
        string='Accrual Entries',
        compute='_compute_accrual_move_count',
    )

    def _get_accrual_moves(self):
        """The accrual entries linked to the lines of these orders."""
        self.ensure_one()
        return self.order_line.accrual_move_ids

    def _get_active_accrual_moves(self):
        """The accrual entries of these orders still active today."""
        self.ensure_one()
        today = fields.Date.context_today(self)
        active = self.env['account.move']._get_active_accrual_domain(today)
        return self._get_accrual_moves().filtered_domain(active)

    @api.depends('order_line.accrual_move_ids')
    def _compute_accrual_move_count(self):
        for order in self:
            order.accrual_move_count = len(order._get_active_accrual_moves())

    def action_open_accrual_moves(self):
        """Open the accrual entries still active on this order."""
        self.ensure_one()
        open_moves = self._get_active_accrual_moves()
        act = self.env['ir.actions.act_window']._for_xml_id(
            'account_reports.action_view_account_accrual_entries'
        )
        act['domain'] = [('id', 'in', open_moves.ids or [-1])]
        return act
