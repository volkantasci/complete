# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""The accrual entry point of a purchase order line.

Community's server action action_accrued_expense_entry_purchase_order_line
calls records.action_open_accrual_wizard(); this module supplies that method.
The accrual engine itself (wizard fields, candidate selection, entries and
their reversal) is Community's account.accrued.orders.wizard.

The at-date fields (qty_received_at_date, qty_invoiced_at_date,
amount_to_invoice_at_date) are non-stored computes depending on the
accrual_entry_date context. Pivot/read_group aggregates for them are answered
faithfully by aggregating the computed records of each group under that same
context (id:recordset SQL pull + Python aggregate).
"""

from odoo import _, fields, models
from odoo.tools.sql import SQL

ACCRUAL_AT_DATE_AGGREGATORS = ('sum', 'avg', 'min', 'max')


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

    def _read_group_select(self, table, aggregate_spec: str) -> SQL:
        """Aggregate non-stored at-date fields through their computed records.

        The fields have no SQL column and depend on accrual_entry_date; each
        group is collected as a recordset and aggregated in Python under the
        caller's context (same values as the computed fields on the records).
        """
        fname, _property, func = aggregate_spec.partition(':')
        if (
            fname in self._ACCRUAL_AT_DATE_FIELDS
            and func in ACCRUAL_AT_DATE_AGGREGATORS
        ):
            return super()._read_group_select(table, 'id:recordset')
        return super()._read_group_select(table, aggregate_spec)

    def _read_group_postprocess_aggregate(self, aggregate_spec, raw_values):
        fname, _property, func = aggregate_spec.partition(':')
        if (
            fname in self._ACCRUAL_AT_DATE_FIELDS
            and func in ACCRUAL_AT_DATE_AGGREGATORS
        ):
            column = super()._read_group_postprocess_aggregate(
                'id:recordset', raw_values
            )
            return (self._accrual_aggregate(records, fname, func) for records in column)
        return super()._read_group_postprocess_aggregate(aggregate_spec, raw_values)

    def _accrual_aggregate(self, records, field_name, func):
        values = records.mapped(field_name)
        if func == 'sum':
            return sum(values)
        if not values:
            return False
        if func == 'avg':
            return sum(values) / len(values)
        if func == 'min':
            return min(values)
        return max(values)

    _ACCRUAL_AT_DATE_FIELDS = (
        'qty_received_at_date',
        'qty_invoiced_at_date',
        'amount_to_invoice_at_date',
    )
