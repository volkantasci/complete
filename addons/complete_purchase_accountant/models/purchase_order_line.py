# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""The accrual entry point of a purchase order line.

Community's server action action_accrued_expense_entry_purchase_order_line
calls records.action_open_accrual_wizard(); this module supplies that method.
The accrual engine itself (wizard fields, candidate selection, entries and
their reversal) is Community's account.accrued.orders.wizard.
"""

from odoo import _, fields, models


class PurchaseOrderLine(models.Model):
    _inherit = 'purchase.order.line'

    def _get_accrual_wizard_context(self):
        """Context of the wizard opened for these lines."""
        self.ensure_one()
        today = fields.Date.to_string(fields.Date.context_today(self))
        return {
            'active_model': 'purchase.order.line',
            'active_ids': self.ids,
            'default_accrual_type': self._get_accrual_type(),
            'default_date': today,
            'accrual_entry_date': today,
            'accrual_allow_mixed_currencies': True,
        }

    def _get_accrual_type(self):
        """Accrual section the wizard opens on.

        A line whose amount still to receive or bill is negative is a
        prepaid expense (billed ahead of receipt); every other line starts on
        bills to receive. The amount check stays with the wizard.
        """
        today = fields.Date.context_today(self)
        dated = self.with_context(accrual_entry_date=fields.Date.to_string(today))
        amounts = sum(dated.mapped('amount_to_invoice_at_date'))
        return 'billed_not_received' if amounts < 0 else 'bill_to_receive'

    def action_open_accrual_wizard(self):
        """Return the wizard window action for the selected lines."""
        if not self:
            return False
        self.check_access('read')
        return {
            'type': 'ir.actions.act_window',
            'name': _('Make Accrual Entries'),
            'res_model': 'account.accrued.orders.wizard',
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'new',
            'context': self._get_accrual_wizard_context(),
        }
