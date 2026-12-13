# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class AccountJournal(models.Model):
    _inherit = 'account.journal'

    def open_action(self, *args, **kwargs):
        action_name = self.env.context.get('action_name') or kwargs.get('action_name') or ''
        is_bills_action = (
            action_name == 'action_move_in_invoice_type'
            or str(action_name).endswith('.action_move_in_invoice_type')
        )
        if is_bills_action:
            ctx = dict(self.env.context)
            ctx.pop('search_default_in_invoice', None)
            ctx['search_view_id'] = self.env.ref(
                'account_3way_match.account_invoice_filter_inherit_account_3way_match'
            ).id
            self = self.with_context(ctx)
        res = super().open_action(*args, **kwargs)
        if is_bills_action and isinstance(res, dict):
            res['search_view_id'] = self.env.ref(
                'account_3way_match.account_invoice_filter_inherit_account_3way_match'
            ).id
        return res

    def _get_to_pay_select(self):
        original_query = super()._get_to_pay_select()
        if 'release_to_pay' not in original_query:
            adjusted = original_query.replace(
                'WHERE',
                "WHERE am.release_to_pay IN ('yes', 'exception') AND",
                1
            )
            return adjusted
        return original_query

    def _get_draft_sales_purchases_query(self):
        original_query = super()._get_draft_sales_purchases_query()
        if 'release_to_pay' not in original_query:
            adjusted = original_query.replace(
                'WHERE',
                "WHERE (am.release_to_pay = 'yes' OR am.invoice_date_due < CURRENT_DATE) AND",
                1
            )
            return adjusted
        return original_query
