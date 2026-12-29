# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import _, fields, models
from odoo.tools import float_compare


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    subscription_id = fields.Many2one(
        comodel_name="sale.order",
        string="Subscription",
        index=True,
        copy=True,
    )
    subscription_mrr = fields.Monetary(
        string="Subscription MRR",
        currency_field="company_currency_id",
        copy=False,
    )
    deferred_start_date = fields.Date("Start Date", index="btree_not_null")
    deferred_end_date = fields.Date("End Date", index="btree_not_null")


class AccountMove(models.Model):
    _inherit = "account.move"

    # ------------------------------------------------------------------
    # R29 — refund lifecycle and next-invoice-date reset
    # ------------------------------------------------------------------

    def _is_upsell_refund(self):
        """True when every invoice line of this out-refund belongs to an upsell order."""
        self.ensure_one()
        lines = self.invoice_line_ids.filtered(lambda ln: ln.display_type == "product")
        if not lines:
            return False
        orders = lines.sale_line_ids.order_id
        if not orders:
            return False
        return all(order.subscription_state == "7_upsell" for order in orders)

    def _subscription_refund_subscriptions(self):
        self.ensure_one()
        return self.invoice_line_ids.filtered(
            lambda ln: ln.display_type == "product" and ln.subscription_id
        ).mapped("subscription_id")

    def _is_subscription_refund_resettable(self):
        """Out-refund matching its reversed move on subscription, currency and total (R29.1)."""
        self.ensure_one()
        if self.move_type != "out_refund" or not self.reversed_entry_id:
            return False
        if self._is_upsell_refund():
            return False
        reversed_move = self.reversed_entry_id
        refund_subs = set(self._subscription_refund_subscriptions().ids)
        if not refund_subs:
            return False
        reversed_subs = set(
            reversed_move.invoice_line_ids.filtered(
                lambda ln: ln.display_type == "product" and ln.subscription_id
            ).mapped("subscription_id").ids
        )
        if refund_subs != reversed_subs:
            return False
        if self.currency_id != reversed_move.currency_id:
            return False
        return (
            float_compare(
                self.amount_total,
                reversed_move.amount_total,
                precision_rounding=self.currency_id.rounding,
            )
            == 0
        )

    def _get_earliest_deferred_period(self):
        """Earliest deferred start date and the end date of that period's lines."""
        self.ensure_one()
        dated = [
            (ln.deferred_start_date, ln.deferred_end_date)
            for ln in self.invoice_line_ids
            if ln.display_type == "product" and ln.deferred_start_date and ln.deferred_end_date
        ]
        if not dated:
            return False, False
        start_dt = min(start for start, _end in dated)
        end_dt = max(end for start, end in dated if start == start_dt)
        return start_dt, end_dt

    def _post_subscription_effect(self):
        """Advance next invoice date for posted subscription invoices (R29.1 / R43)."""
        self.ensure_one()
        if self.move_type != "out_invoice":
            return
        subs = self._subscription_refund_subscriptions()
        start_dt, end_dt = self._get_earliest_deferred_period()
        if not (subs and start_dt and end_dt):
            return
        for sub in subs:
            if sub.next_invoice_date == start_dt:
                sub.write({"next_invoice_date": end_dt + timedelta(days=1)})

    def _handle_subscription_refund_post(self):
        """Post-processing for an out-refund of a subscription (R29.1)."""
        self.ensure_one()
        if self._is_upsell_refund():
            return
        subs = self._subscription_refund_subscriptions()
        if not subs:
            return
        resettable = self._is_subscription_refund_resettable()
        start_dt, end_dt = self._get_earliest_deferred_period()
        expected_next = end_dt + timedelta(days=1) if end_dt else False
        reset_subs = self.env["sale.order"]
        if resettable and start_dt and expected_next:
            reset_subs = subs.filtered(lambda s: s.next_invoice_date == expected_next)
            if reset_subs:
                reset_subs.write({"next_invoice_date": start_dt})
        for sub in subs:
            if sub in reset_subs:
                body = _(
                    "Full refund %(move)s posted; the next invoice date was reset to %(date)s.",
                    move=self.display_name,
                    date=start_dt,
                )
            elif resettable:
                body = _(
                    "Full refund %(move)s posted; the next invoice date was left unchanged. "
                    "Please check the next billing date.",
                    move=self.display_name,
                )
            else:
                body = _(
                    "Refund %(move)s posted; the next invoice date was not reset. "
                    "Please check the next billing date.",
                    move=self.display_name,
                )
            sub.message_post(body=body, subtype_xmlid="mail.mt_note")

    def _undo_subscription_post_effect(self, action="draft"):
        """Reset next invoice date when a subscription invoice/refund returns to draft (R29.2)."""
        if action != "draft":
            return
        for move in self:
            if move.state == "posted":
                continue
            if not move.posted_before:
                continue
            resettable_move = move.move_type == "out_invoice" or (
                move.move_type == "out_refund" and move._is_subscription_refund_resettable()
            )
            if not resettable_move:
                continue
            subs = move._subscription_refund_subscriptions()
            start_dt, end_dt = move._get_earliest_deferred_period()
            if not (subs and start_dt and end_dt):
                continue
            expected_next = end_dt + timedelta(days=1)
            reset_subs = subs.filtered(
                lambda s, expected_next=expected_next: s.next_invoice_date == expected_next
            )
            if reset_subs:
                reset_subs.write({"next_invoice_date": start_dt})
            for sub in subs:
                if sub in reset_subs:
                    body = _(
                        "Document %(move)s was unposted; the next invoice date was reset "
                        "to %(date)s.",
                        move=move.display_name,
                        date=start_dt,
                    )
                else:
                    body = _(
                        "Document %(move)s was unposted; the next invoice date was left "
                        "unchanged. Please check the next billing date.",
                        move=move.display_name,
                    )
                sub.message_post(body=body, subtype_xmlid="mail.mt_note")

    def _post(self, soft=True):
        posted = super()._post(soft=soft)
        for move in posted.filtered(lambda m: m.state == "posted"):
            move._post_subscription_effect()
            if move.move_type == "out_refund":
                move._handle_subscription_refund_post()
        return posted

    def button_draft(self):
        res = super().button_draft()
        self._undo_subscription_post_effect(action="draft")
        return res
