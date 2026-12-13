# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models
from odoo.tools import SQL


class CompleteThreeWayJournal(models.Model):
    _inherit = "account.journal"

    def open_action(self, *args, **kwargs):
        action_name = self.env.context.get("action_name") or kwargs.get("action_name") or ""
        is_bills_action = (
            action_name == "action_move_in_invoice_type"
            or str(action_name).endswith(".action_move_in_invoice_type")
        )
        if is_bills_action:
            ctx = dict(self.env.context)
            ctx.pop("search_default_in_invoice", None)
            ctx["search_view_id"] = self.env.ref(
                "account_3way_match.account_invoice_filter_inherit_account_3way_match"
            ).id
            self = self.with_context(ctx)
        res = super().open_action(*args, **kwargs)
        if is_bills_action and isinstance(res, dict):
            res["search_view_id"] = self.env.ref(
                "account_3way_match.account_invoice_filter_inherit_account_3way_match"
            ).id
        return res

    def _get_to_pay_select(self) -> SQL:
        return SQL(
            "(account_move.move_type NOT IN ('in_invoice', 'in_refund', 'in_receipt') "
            "OR account_move.release_to_pay IN ('yes', 'exception')) AS to_pay"
        )

    def _get_draft_sales_purchases_query(self):
        query = super()._get_draft_sales_purchases_query()
        query.add_where(
            SQL(
                "(account_move.move_type NOT IN ('in_invoice', 'in_refund', 'in_receipt') "
                "OR account_move.release_to_pay = 'yes' "
                "OR account_move.invoice_date_due < %s)",
                fields.Date.context_today(self),
            )
        )
        return query
