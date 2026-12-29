# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from dateutil.relativedelta import relativedelta
from markupsafe import Markup, escape
from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from .sale_order_log import SUBSCRIPTION_STATES

ST_DRAFT = "1_draft"
ST_RENEWAL = "2_renewal"
ST_PROGRESS = "3_progress"
ST_PAUSED = "4_paused"
ST_RENEWED = "5_renewed"
ST_CHURN = "6_churn"
ST_UPSELL = "7_upsell"
OPEN_SUB_STATES = (ST_PROGRESS, ST_PAUSED)
SUBSCRIPTION_PROGRESS_STATE = [ST_PROGRESS, ST_PAUSED]

EV_NEW = "0_creation"
EV_EXP = "1_expansion"
EV_CON = "15_contraction"
EV_CHURN = "2_churn"


class SaleOrder(models.Model):
    _name = "sale.order"
    _inherit = ["sale.order", "rating.mixin"]

    is_subscription = fields.Boolean(
        string="Subscription",
        compute="_calc_is_subscription",
        store=True,
        readonly=False,
        index=True,
        copy=True,
    )
    subscription_state = fields.Selection(
        selection=SUBSCRIPTION_STATES,
        string="Subscription Status",
        compute="_calc_subscription_state",
        store=True,
        readonly=False,
        tracking=True,
        index=True,
        copy=False,
        group_expand="_group_expand_states",
    )
    plan_id = fields.Many2one(
        "sale.subscription.plan",
        string="Recurring Plan",
        tracking=True,
        index=True,
    )
    subscription_id = fields.Many2one(
        "sale.order",
        string="Parent Subscription",
        copy=False,
        index=True,
    )
    origin_order_id = fields.Many2one(
        "sale.order",
        string="First Contract",
        copy=False,
        index=True,
    )
    subscription_child_ids = fields.One2many(
        "sale.order",
        "subscription_id",
        string="Related Quotations",
    )
    first_contract_date = fields.Date(string="First Contract Date", copy=False, index=True)
    start_date = fields.Date(string="Start Date", tracking=True, copy=False)
    last_invoice_date = fields.Date(string="Last Invoice Date", copy=False)
    next_invoice_date = fields.Date(string="Next Invoice", tracking=True, copy=False, index=True)
    end_date = fields.Date(string="End Date", tracking=True, copy=False)
    user_pause_start = fields.Date(string="Customer Pause Date", copy=False)
    recurring_total = fields.Monetary(
        string="Recurring",
        currency_field="currency_id",
        compute="_calc_recurring_totals",
        store=True,
    )
    recurring_monthly = fields.Monetary(
        string="MRR",
        currency_field="currency_id",
        compute="_calc_recurring_totals",
        store=True,
        tracking=True,
    )
    non_recurring_total = fields.Monetary(
        string="Non Recurring",
        currency_field="currency_id",
        compute="_calc_recurring_totals",
        store=True,
    )
    close_reason_id = fields.Many2one(
        "sale.order.close.reason",
        string="Close Reason",
        tracking=True,
        copy=False,
    )
    payment_token_id = fields.Many2one("payment.token", string="Payment Token", copy=False)
    payment_exception = fields.Boolean(string="Payment Failure", default=False, copy=False)
    pending_transaction = fields.Boolean(string="Pending Payment", default=False, copy=False)
    is_closing = fields.Boolean(string="Closing", compute="_calc_is_closing", store=True)
    warn_system_closing = fields.Boolean(
        string="Overdue Auto-Close Warning", compute="_calc_runtime_flags"
    )
    display_late = fields.Boolean(string="Invoice Overdue", compute="_calc_runtime_flags")
    is_future_start = fields.Boolean(string="Future Start", compute="_calc_runtime_flags")
    renewal_count = fields.Integer(string="Renewal Quotations", compute="_calc_genealogy_counts")
    upsell_count = fields.Integer(string="Upsell Quotations", compute="_calc_genealogy_counts")
    history_count = fields.Integer(string="Sales History Count", compute="_calc_genealogy_counts")
    is_renewing = fields.Boolean(string="To Renew", compute="_calc_is_renewing", store=True)
    is_upselling = fields.Boolean(string="Has Upsell Quote", compute="_calc_genealogy_counts")
    starred_user_ids = fields.Many2many(
        "res.users",
        "sale_order_starred_user_rel",
        "order_id",
        "user_id",
        string="Starred By",
        copy=False,
    )
    starred = fields.Boolean(
        string="Favorite",
        compute="_calc_starred",
        inverse="_write_starred",
        search="_find_starred",
    )
    internal_note = fields.Html(string="Contract Notes", copy=True)
    internal_note_display = fields.Html(
        string="Shared Contract Notes",
        compute="_calc_shared_note",
        inverse="_write_shared_note",
    )
    order_log_ids = fields.One2many("sale.order.log", "order_id", string="MRR Logs")

    @api.model
    def _group_expand_states(self, states, domain):
        columns = [ST_DRAFT, ST_PROGRESS, ST_PAUSED, ST_CHURN]
        for st in states:
            if st not in columns:
                columns.append(st)
        return columns

    def write(self, vals):
        res = super().write(vals)
        if "plan_id" in vals or "start_date" in vals:
            for order in self:
                if order.subscription_state == ST_UPSELL and order.state in ("draft", "sent"):
                    order.order_line._recompute_subscription_upsell_discount()
        return res

    def _track_log_get_default_subtype(self, track_init_values):
        """End-date tracking only emails followers while the subscription is running (R33)."""
        self.ensure_one()
        if "end_date" in track_init_values and self.subscription_state in OPEN_SUB_STATES:
            return self.env.ref("mail.mt_comment")
        return super()._track_log_get_default_subtype(track_init_values)

    @api.depends("plan_id", "order_line.recurring_invoice", "subscription_state")
    def _calc_is_subscription(self):
        for sub in self:
            if sub.subscription_state == ST_UPSELL:
                sub.is_subscription = False
            elif sub.plan_id or any(sub.order_line.mapped("recurring_invoice")):
                sub.is_subscription = True

    @api.depends("is_subscription", "state")
    def _calc_subscription_state(self):
        for sub in self:
            if not sub.is_subscription and sub.subscription_state != ST_UPSELL:
                if not sub.subscription_state:
                    sub.subscription_state = False
                continue
            if not sub.subscription_state:
                sub.subscription_state = ST_DRAFT

    @api.depends(
        "order_line.price_subtotal",
        "order_line.recurring_invoice",
        "order_line.recurring_monthly",
        "order_line.display_type",
        "plan_id",
    )
    def _calc_recurring_totals(self):
        for sub in self:
            rec_sum = 0.0
            mrr_sum = 0.0
            one_time_sum = 0.0
            for ln in sub.order_line:
                if ln.display_type:
                    continue
                if ln.recurring_invoice:
                    rec_sum += ln.price_subtotal
                    mrr_sum += ln.recurring_monthly
                else:
                    one_time_sum += ln.price_subtotal
            sub.recurring_total = sub.currency_id.round(rec_sum)
            sub.recurring_monthly = sub.currency_id.round(mrr_sum)
            sub.non_recurring_total = sub.currency_id.round(one_time_sum)

    @api.depends("subscription_state", "end_date")
    def _calc_is_closing(self):
        now_day = fields.Date.context_today(self)
        for sub in self:
            sub.is_closing = bool(
                sub.subscription_state in OPEN_SUB_STATES
                and sub.end_date
                and sub.end_date >= now_day
            )

    @api.depends(
        "subscription_state",
        "next_invoice_date",
        "start_date",
        "plan_id.auto_close_limit",
    )
    def _calc_runtime_flags(self):
        now_day = fields.Date.context_today(self)
        for sub in self:
            active_flag = sub.subscription_state in OPEN_SUB_STATES
            sub.display_late = bool(
                active_flag and sub.next_invoice_date and sub.next_invoice_date < now_day
            )
            sub.is_future_start = bool(active_flag and sub.start_date and sub.start_date > now_day)
            grace = sub.plan_id.auto_close_limit if sub.plan_id else 0
            sub.warn_system_closing = bool(
                active_flag
                and grace > 0
                and sub.next_invoice_date
                and (now_day - sub.next_invoice_date).days >= grace
            )

    @api.depends(
        "subscription_child_ids.subscription_state",
        "subscription_child_ids.state",
        "subscription_state",
    )
    def _calc_is_renewing(self):
        for sub in self:
            has_ren = bool(
                sub.subscription_child_ids.filtered(
                    lambda c: c.state != "cancel" and c.subscription_state == ST_RENEWAL
                )
            )
            sub.is_renewing = has_ren or sub.subscription_state == ST_RENEWAL

    @api.depends(
        "subscription_child_ids.subscription_state",
        "subscription_child_ids.state",
        "origin_order_id",
        "subscription_state",
    )
    def _calc_genealogy_counts(self):
        for sub in self:
            live_children = sub.subscription_child_ids.filtered(lambda c: c.state != "cancel")
            ren_set = live_children.filtered(lambda c: c.subscription_state == ST_RENEWAL)
            up_set = live_children.filtered(lambda c: c.subscription_state == ST_UPSELL)
            sub.renewal_count = len(ren_set)
            sub.upsell_count = len(up_set)
            sub.is_upselling = bool(up_set)
            anchor = sub.origin_order_id or sub
            family_cnt = (
                self.env["sale.order"].search_count(
                    ["|", ("id", "=", anchor.id), ("origin_order_id", "=", anchor.id)]
                )
                if anchor.id
                else 1
            )
            sub.history_count = family_cnt if family_cnt >= 2 else 0

    @api.depends("starred_user_ids")
    def _calc_starred(self):
        me = self.env.user.id
        for sub in self:
            sub.starred = me in sub.starred_user_ids.ids

    def _write_starred(self):
        me = self.env.user.id
        for sub in self:
            cmd = Command.link(me) if sub.starred else Command.unlink(me)
            sub.starred_user_ids = [cmd]

    def _find_starred(self, op, val):
        want = (op == "=" and val) or (op == "!=" and not val)
        return [("starred_user_ids", "in" if want else "not in", [self.env.user.id])]

    @api.depends("internal_note", "origin_order_id.internal_note")
    def _calc_shared_note(self):
        for sub in self:
            anchor = sub.origin_order_id or sub
            sub.internal_note_display = anchor.internal_note

    def _write_shared_note(self):
        for sub in self:
            anchor = sub.origin_order_id or sub
            anchor.internal_note = sub.internal_note_display
            if sub != anchor:
                sub.internal_note = sub.internal_note_display

    @api.onchange("sale_order_template_id")
    def _on_pick_subscription_template(self):
        tpl = self.sale_order_template_id
        if not (tpl and tpl.is_subscription):
            return
        self.is_subscription = True
        if tpl.plan_id:
            self.plan_id = tpl.plan_id
        if not tpl.is_unlimited and tpl.duration_value > 0:
            origin_dt = self.start_date or fields.Date.context_today(self)
            delta_map = {
                "week": relativedelta(weeks=tpl.duration_value),
                "year": relativedelta(years=tpl.duration_value),
                "month": relativedelta(months=tpl.duration_value),
            }
            self.end_date = origin_dt + delta_map.get(
                tpl.duration_unit, relativedelta(months=tpl.duration_value)
            )

    def _compute_extra_total_fields(self):
        super()._compute_extra_total_fields()
        for sub in self:
            if not (sub.is_subscription and sub.recurring_total and sub.non_recurring_total):
                continue
            extra = list(sub.extra_total_fields or [])
            extra.append(
                {
                    "sequence": 2,
                    "name": "subscription",
                    "lines": [
                        {"label": _("Recurring Total"), "value": sub.recurring_total},
                        {"label": _("Non-Recurring Total"), "value": sub.non_recurring_total},
                        {"label": _("Monthly Recurring (MRR)"), "value": sub.recurring_monthly},
                    ],
                }
            )
            sub.extra_total_fields = extra

    def _append_mrr_log(self, ev_type, delta_val, mrr_now, ev_day=None, state_code=None):
        self.ensure_one()
        day = ev_day or fields.Date.context_today(self)
        return self.env["sale.order.log"].create(
            {
                "order_id": self.id,
                "origin_order_id": (self.origin_order_id or self).id,
                "user_id": self.user_id.id,
                "team_id": self.team_id.id,
                "plan_id": self.plan_id.id,
                "company_id": self.company_id.id,
                "currency_id": self.currency_id.id,
                "event_type": ev_type,
                "event_date": day,
                "effective_date": day,
                "recurring_monthly": self.currency_id.round(mrr_now),
                "amount_signed": self.currency_id.round(delta_val),
                "subscription_state": state_code or self.subscription_state,
            }
        )

    def _ensure_invoiced_before_transition(self):
        for sub in self:
            posted_inv = sub.invoice_ids.filtered(
                lambda mv: mv.state == "posted" and mv.move_type == "out_invoice"
            )
            if not posted_inv:
                raise ValidationError(
                    _(
                        "Create and post at least one customer invoice before triggering "
                        "Upsell, Renew, or Close on this contract. Edit or cancel it directly "
                        "while uninvoiced."
                    )
                )

    def _step_billing_date(self, anchor_dt):
        self.ensure_one()
        step = self.plan_id._billing_relativedelta() if self.plan_id else relativedelta(months=1)
        nxt = anchor_dt + step
        if self.plan_id and self.plan_id.billing_first_day:
            nxt = nxt.replace(day=1)
        return nxt

    def _get_future_next_invoice_date(self):
        """Return the next future invoice date shown by the portal Extend Until display.

        The future date is the current next invoice date plus one billing period, minus one
        day. A plan that aligns invoices to the period start moves the future period to the
        first day of its month (month unit) or year (year unit) before subtracting the day.
        The result never passes the subscription end date. The stored next invoice date is
        not modified.
        """
        self.ensure_one()
        if not self.next_invoice_date:
            return False
        step = self.plan_id._billing_relativedelta() if self.plan_id else relativedelta(months=1)
        future_start = self.next_invoice_date + step
        if self.plan_id and self.plan_id.billing_first_day:
            unit = self.plan_id.billing_period_unit
            if unit == "month":
                future_start = future_start.replace(day=1)
            elif unit == "year":
                future_start = future_start.replace(month=1, day=1)
        future_date = future_start - timedelta(days=1)
        if self.end_date and self.end_date < future_start:
            return self.end_date
        return future_date

    def action_confirm(self):
        result = super().action_confirm()
        now_day = fields.Date.context_today(self)
        for sub in self:
            if sub.subscription_state == ST_UPSELL and sub.subscription_id:
                sub._merge_confirmed_upsell()
                continue
            if not sub.is_subscription and (
                sub.plan_id or any(sub.order_line.mapped("recurring_invoice"))
            ):
                sub.is_subscription = True
            if not sub.is_subscription:
                continue
            begin = sub.start_date or now_day
            if sub.subscription_state == ST_RENEWAL and sub.subscription_id:
                prev_sub = sub.subscription_id
                old_mrr = prev_sub.recurring_monthly
                renewed_reason = self.env.ref(
                    "sale_subscription.close_reason_renewed", raise_if_not_found=False
                )
                parent_vals = {"subscription_state": ST_RENEWED}
                if renewed_reason:
                    parent_vals["close_reason_id"] = renewed_reason.id
                prev_sub.write(parent_vals)
                sub.write(
                    {
                        "subscription_state": ST_PROGRESS,
                        "origin_order_id": (prev_sub.origin_order_id or prev_sub).id,
                        "first_contract_date": prev_sub.first_contract_date
                        or prev_sub.start_date
                        or now_day,
                        "start_date": begin,
                        "next_invoice_date": sub.next_invoice_date or begin,
                    }
                )
                diff = sub.currency_id.round(sub.recurring_monthly - old_mrr)
                if diff > 0:
                    sub._append_mrr_log(EV_EXP, diff, sub.recurring_monthly, now_day)
                elif diff < 0:
                    sub._append_mrr_log(EV_CON, diff, sub.recurring_monthly, now_day)
            elif sub.subscription_state in (False, ST_DRAFT):
                sub.write(
                    {
                        "subscription_state": ST_PROGRESS,
                        "origin_order_id": sub.origin_order_id.id or sub.id,
                        "first_contract_date": sub.first_contract_date or begin,
                        "start_date": begin,
                        "next_invoice_date": sub.next_invoice_date or begin,
                    }
                )
                if sub.recurring_monthly:
                    sub._append_mrr_log(
                        EV_NEW, sub.recurring_monthly, sub.recurring_monthly, now_day
                    )
        return result

    def _merge_confirmed_upsell(self):
        self.ensure_one()
        base_sub = self.subscription_id
        if not base_sub:
            return
        old_mrr = base_sub.recurring_monthly
        for ln in self.order_line.filtered(lambda r: not r.display_type and r.product_id):
            if ln.parent_line_id and ln.parent_line_id.order_id == base_sub:
                ln.parent_line_id.write(
                    {"product_uom_qty": ln.parent_line_id.product_uom_qty + ln.product_uom_qty}
                )
            elif ln.recurring_invoice:
                self.env["sale.order.line"].create(
                    {
                        "order_id": base_sub.id,
                        "product_id": ln.product_id.id,
                        "name": ln.name,
                        "product_uom_qty": ln.product_uom_qty,
                        "price_unit": ln.price_unit,
                        "tax_ids": [Command.set(ln.tax_ids.ids)],
                        "recurring_invoice": True,
                    }
                )
        base_sub._calc_recurring_totals()
        diff = base_sub.currency_id.round(base_sub.recurring_monthly - old_mrr)
        if diff > 0:
            base_sub._append_mrr_log(EV_EXP, diff, base_sub.recurring_monthly)
        elif diff < 0:
            base_sub._append_mrr_log(EV_CON, diff, base_sub.recurring_monthly)

    def action_cancel(self):
        for sub in self:
            if sub.is_subscription and sub.subscription_state in (ST_PROGRESS, ST_RENEWED):
                raise UserError(
                    _(
                        "Active or renewed contracts cannot be cancelled directly. "
                        "Use the Close button to terminate the subscription."
                    )
                )
        return super().action_cancel()

    def _calc_prorate_pct(self):
        self.ensure_one()
        now_day = fields.Date.context_today(self)
        if not self.next_invoice_date or self.next_invoice_date <= now_day:
            return 0.0
        cycle_start = self.last_invoice_date or self.start_date or now_day
        span = max((self.next_invoice_date - cycle_start).days, 1)
        left = max((self.next_invoice_date - now_day).days, 0)
        return round((1.0 - (left / float(span))) * 100.0, 2) if left < span else 0.0

    def _build_win_act(self, title, model="sale.order", mode="form", **extra):
        payload = {
            "name": title,
            "type": "ir.actions.act_window",
            "res_model": model,
            "view_mode": mode,
        }
        payload.update(extra)
        return payload

    def prepare_upsell_order(self):
        self.ensure_one()
        self._ensure_invoiced_before_transition()
        disc_pct = self._calc_prorate_pct()
        rows = [
            Command.create(
                {
                    "product_id": ln.product_id.id,
                    "name": ln.name,
                    "product_uom_qty": 1.0,
                    "price_unit": ln.price_unit,
                    "discount": disc_pct if ln.product_id.allow_prorated_price else 0.0,
                    "tax_ids": [Command.set(ln.tax_ids.ids)],
                    "recurring_invoice": True,
                    "parent_line_id": ln.id,
                }
            )
            for ln in self.order_line.filtered(lambda r: not r.display_type and r.recurring_invoice)
        ]
        if disc_pct > 0:
            rows.append(
                Command.create(
                    {
                        "display_type": "subscription_discount",
                        "name": _(
                            "Prorated adjustment: %.2f%% discount until next billing on %s.",
                            disc_pct,
                            self.next_invoice_date,
                        ),
                    }
                )
            )
        child = self.env["sale.order"].create(
            {
                "partner_id": self.partner_id.id,
                "partner_invoice_id": self.partner_invoice_id.id,
                "partner_shipping_id": self.partner_shipping_id.id,
                "pricelist_id": self.pricelist_id.id,
                "payment_term_id": self.payment_term_id.id,
                "user_id": self.user_id.id,
                "team_id": self.team_id.id,
                "company_id": self.company_id.id,
                "plan_id": self.plan_id.id,
                "is_subscription": False,
                "subscription_state": ST_UPSELL,
                "subscription_id": self.id,
                "origin_order_id": (self.origin_order_id or self).id,
                "next_invoice_date": self.next_invoice_date,
                "order_line": rows,
            }
        )
        self.message_post(
            body=Markup("<p>%s <a href='#' data-oe-model='sale.order' data-oe-id='%d'>%s</a></p>")
            % (escape(_("Created upsell quotation:")), child.id, escape(child.name)),
            subtype_xmlid="mail.mt_note",
        )
        return self._build_win_act(_("Upsell Quotation"), res_id=child.id, views=[(False, "form")])

    def prepare_renewal_order(self):
        self.ensure_one()
        self._ensure_invoiced_before_transition()
        rows = [
            Command.create(
                {
                    "product_id": ln.product_id.id,
                    "name": ln.name,
                    "product_uom_qty": ln.product_uom_qty,
                    "price_unit": ln.price_unit,
                    "discount": ln.discount,
                    "tax_ids": [Command.set(ln.tax_ids.ids)],
                    "recurring_invoice": ln.recurring_invoice,
                }
            )
            for ln in self.order_line.filtered(lambda r: not r.display_type)
        ]
        target_dt = self.next_invoice_date or fields.Date.context_today(self)
        child = self.env["sale.order"].create(
            {
                "partner_id": self.partner_id.id,
                "partner_invoice_id": self.partner_invoice_id.id,
                "partner_shipping_id": self.partner_shipping_id.id,
                "pricelist_id": self.pricelist_id.id,
                "payment_term_id": self.payment_term_id.id,
                "user_id": self.user_id.id,
                "team_id": self.team_id.id,
                "company_id": self.company_id.id,
                "plan_id": self.plan_id.id,
                "is_subscription": True,
                "subscription_state": ST_RENEWAL,
                "subscription_id": self.id,
                "origin_order_id": (self.origin_order_id or self).id,
                "first_contract_date": self.first_contract_date or self.start_date,
                "start_date": target_dt,
                "next_invoice_date": target_dt,
                "internal_note": self.internal_note,
                "order_line": rows,
            }
        )
        self.message_post(
            body=Markup("<p>%s <a href='#' data-oe-model='sale.order' data-oe-id='%d'>%s</a></p>")
            % (escape(_("Created renewal quotation:")), child.id, escape(child.name)),
            subtype_xmlid="mail.mt_note",
        )
        return self._build_win_act(_("Renewal Quotation"), res_id=child.id, views=[(False, "form")])

    def create_alternative(self):
        self.ensure_one()
        clone = self.copy(
            {
                "subscription_id": self.subscription_id.id,
                "origin_order_id": self.origin_order_id.id,
                "subscription_state": self.subscription_state,
                "is_subscription": self.is_subscription,
            }
        )
        return self._build_win_act(
            _("Alternative Quotation"), res_id=clone.id, views=[(False, "form")]
        )

    def pause_subscription(self):
        now_day = fields.Date.context_today(self)
        for sub in self:
            if sub.subscription_state != ST_PROGRESS:
                continue
            payload = {"subscription_state": ST_PAUSED}
            if self.env.user.share:
                payload["user_pause_start"] = now_day
            sub.write(payload)
            sub.message_post(body=_("Subscription paused."), subtype_xmlid="mail.mt_note")
        return True

    def resume_subscription(self):
        for sub in self:
            if sub.subscription_state != ST_PAUSED:
                continue
            sub.write({"subscription_state": ST_PROGRESS, "user_pause_start": False})
            sub.message_post(body=_("Subscription resumed."), subtype_xmlid="mail.mt_note")
        return True

    def action_open_close_wizard(self):
        self.ensure_one()
        self._ensure_invoiced_before_transition()
        vid = self.env.ref("sale_subscription.sale_subscription_close_reason_wizard_form").id
        return self._build_win_act(
            _("Close Subscription"),
            model="sale.subscription.close.reason.wizard",
            views=[(vid, "form")],
            target="new",
            context={"default_order_id": self.id},
        )

    def action_open_change_customer_wizard(self):
        self.ensure_one()
        vid = self.env.ref("sale_subscription.sale_subscription_change_customer_wizard_form").id
        return self._build_win_act(
            _("Change Customer"),
            model="sale.subscription.change.customer.wizard",
            views=[(vid, "form")],
            target="new",
            context={
                "default_order_id": self.id,
                "default_partner_id": self.partner_id.id,
                "default_partner_invoice_id": self.partner_invoice_id.id,
                "default_partner_shipping_id": self.partner_shipping_id.id,
            },
        )

    def set_close(self, close_reason_id=False, close_date=None, skip_invoice_check=False):
        now_day = fields.Date.context_today(self)
        for sub in self:
            if not skip_invoice_check:
                sub._ensure_invoiced_before_transition()
            eff = close_date or now_day
            payload = {"end_date": eff}
            if close_reason_id:
                payload["close_reason_id"] = close_reason_id
            if eff <= now_day:
                old_mrr = sub.recurring_monthly
                payload["subscription_state"] = ST_CHURN
                sub.write(payload)
                if old_mrr:
                    sub._append_mrr_log(EV_CHURN, -old_mrr, 0.0, eff, state_code=ST_CHURN)
                sub.message_post(
                    body=_("Subscription closed effective %s.", eff),
                    subtype_xmlid="mail.mt_note",
                )
            else:
                sub.write(payload)
                sub.message_post(
                    body=_("Subscription scheduled to close on %s.", eff),
                    subtype_xmlid="mail.mt_note",
                )
        return True

    def set_open(self):
        now_day = fields.Date.context_today(self)
        for sub in self:
            if sub.subscription_state not in (ST_PAUSED, ST_CHURN):
                continue
            reopening = sub.subscription_state == ST_CHURN
            sub.write(
                {
                    "subscription_state": ST_PROGRESS,
                    "end_date": False,
                    "close_reason_id": False,
                    "user_pause_start": False,
                    "next_invoice_date": sub.next_invoice_date or now_day,
                }
            )
            if reopening and sub.recurring_monthly:
                sub._append_mrr_log(EV_NEW, sub.recurring_monthly, sub.recurring_monthly, now_day)
            sub.message_post(body=_("Subscription reopened."), subtype_xmlid="mail.mt_note")
        return True

    def reopen_order(self):
        return self.set_open()

    def open_subscription_history(self):
        self.ensure_one()
        anchor = self.origin_order_id or self
        act = self.env["ir.actions.act_window"]._for_xml_id(
            "sale_subscription.sale_subscription_action"
        )
        act["name"] = _("Sales History")
        act["domain"] = ["|", ("id", "=", anchor.id), ("origin_order_id", "=", anchor.id)]
        act["context"] = {}
        return act

    def open_subscription_renewal(self):
        self.ensure_one()
        children = self.subscription_child_ids.filtered(
            lambda c: c.subscription_state == ST_RENEWAL and c.state != "cancel"
        )
        act = self.env["ir.actions.act_window"]._for_xml_id(
            "sale_subscription.sale_subscription_action_quotes"
        )
        act["name"] = _("Renewal Quotations")
        act["domain"] = [("id", "in", children.ids)]
        if len(children) == 1:
            act.update({"view_mode": "form", "views": [(False, "form")], "res_id": children.id})
        return act

    def open_subscription_upsell(self):
        self.ensure_one()
        children = self.subscription_child_ids.filtered(
            lambda c: c.subscription_state == ST_UPSELL and c.state != "cancel"
        )
        act = self.env["ir.actions.act_window"]._for_xml_id(
            "sale_subscription.sale_subscription_action_upsell"
        )
        act["name"] = _("Upsell Quotations")
        act["domain"] = [("id", "in", children.ids)]
        if len(children) == 1:
            act.update({"view_mode": "form", "views": [(False, "form")], "res_id": children.id})
        return act

    def action_sale_order_log(self):
        self.ensure_one()
        return self._build_win_act(
            _("MRR History — %s", self.name),
            model="sale.order.log",
            mode="list,graph,pivot",
            domain=[("order_id", "=", self.id)],
            context={"default_order_id": self.id},
        )

    def _build_next_cycle_invoice(self, rec_lines=None):
        """Create a recurring invoice for the next billing cycle on active subscriptions."""
        self.ensure_one()
        if rec_lines is None:
            rec_lines = self.order_line.filtered(
                lambda ln: ln.recurring_invoice and ln.product_uom_qty > 0
            )
        if not rec_lines:
            return self.env["account.move"]
        inv_vals = self._prepare_invoice()
        line_vals = []
        for line in rec_lines:
            lvals = line._prepare_invoice_line()
            lvals["quantity"] = line.product_uom_qty
            line_vals.append(Command.create(lvals))
        inv_vals["invoice_line_ids"] = line_vals
        return self.env["account.move"].create(inv_vals)

    def action_create_subscription_invoice(self):
        """Manually generate the next recurring invoice for active subscriptions."""
        self.ensure_one()
        if not self.is_subscription or self.state != "sale":
            raise UserError(_("Invoices can only be generated from confirmed subscriptions."))
        moves = self._create_recurring_invoice(automatic=False)
        if not moves:
            raise UserError(_("There are no invoiceable recurring lines on this subscription."))
        if len(moves) == 1:
            return {
                "type": "ir.actions.act_window",
                "res_model": "account.move",
                "res_id": moves.id,
                "view_mode": "form",
                "views": [(False, "form")],
            }
        return self.action_view_invoice(invoices=moves)

    def _get_recurring_invoice_lines(self):
        """Return the invoiceable recurring lines of this batch grouped by order (R36.1)."""
        lines = self.env["sale.order.line"].search(
            [
                ("order_id", "in", self.ids),
                ("display_type", "=", False),
                ("recurring_invoice", "=", True),
                ("product_uom_qty", ">", 0),
            ]
        )
        return {order.id: order_lines for order, order_lines in lines.grouped("order_id").items()}

    def _cancel_stale_draft_invoices(self):
        """Cancel leftover draft subscription invoices before retrying payment (R36/R37)."""
        self.ensure_one()
        stale = self.env["account.move"].search(
            [
                ("state", "=", "draft"),
                ("move_type", "in", ("out_invoice", "out_refund")),
                ("invoice_line_ids.subscription_id", "=", self.id),
            ]
        )
        for move in stale:
            move.button_cancel()
        return stale

    def _prepare_recurring_payment_transaction(self, invoices):
        """Create the token payment transaction for the recurring invoices (R36.3)."""
        self.ensure_one()
        token = self.payment_token_id
        if not token or not invoices:
            return self.env["payment.transaction"]
        first_invoice = invoices[0]
        amount = sum(invoices.mapped("amount_residual")) or sum(invoices.mapped("amount_total"))
        return (
            self.env["payment.transaction"]
            .sudo()
            .create(
                {
                    "provider_id": token.provider_id.id,
                    "payment_method_id": token.payment_method_id.id,
                    "token_id": token.id,
                    "amount": amount,
                    "currency_id": first_invoice.currency_id.id,
                    "partner_id": first_invoice.partner_id.id,
                    "operation": "online_token",
                    "sale_order_ids": [Command.set(self.ids)],
                    "invoice_ids": [Command.set(invoices.ids)],
                }
            )
        )

    def _notify_recurring_payment_error(self, transaction):
        """Create and send the payment-failure mail to the responsible user (R37)."""
        self.ensure_one()
        partner = self.user_id.partner_id
        if not partner:
            partner = self.env.ref("base.user_admin").partner_id
        reference = transaction.reference or self.name
        subject = _("Payment failed for subscription %(ref)s", ref=reference)
        body = Markup("<p>%s</p>") % _(
            "The automatic payment for subscription %(sub)s failed (reference %(ref)s).",
            sub=self.name,
            ref=reference,
        )
        mail = (
            self.env["mail.mail"]
            .sudo()
            .create(
                {
                    "subject": subject,
                    "email_to": partner.email,
                    "recipient_ids": [Command.set(partner.ids)],
                    "body_html": body,
                    "auto_delete": False,
                }
            )
        )
        mail.send(raise_exception=False)
        return mail

    def _update_recurring_invoice_dates(self, billed_dt):
        self.ensure_one()
        self.write(
            {
                "last_invoice_date": billed_dt,
                "next_invoice_date": self._step_billing_date(billed_dt),
                "payment_exception": False,
            }
        )
        self.order_line.filtered("recurring_invoice").write({"last_invoiced_date": billed_dt})

    def _create_recurring_invoice(self, automatic=False):
        if automatic:
            self = self.with_context(sale_subscription_invoice_cron=True)
        now_day = fields.Date.context_today(self)
        created = self.env["account.move"]
        lines_by_order = self._get_recurring_invoice_lines()
        invoices_by_order = {}
        for sub in self:
            if sub.subscription_state not in (ST_PROGRESS, ST_PAUSED) or sub.state != "sale":
                continue
            if automatic and sub.subscription_state != ST_PROGRESS:
                continue
            billed_dt = sub.next_invoice_date or now_day
            if automatic and sub.payment_token_id:
                sub._cancel_stale_draft_invoices()
            if sub.invoice_status == "to invoice":
                moves = sub._create_invoices()
            else:
                moves = sub._build_next_cycle_invoice(lines_by_order.get(sub.id))
            if not moves:
                if automatic:
                    # Free contract: keep the billing cycle advancing without an invoice.
                    sub.write(
                        {
                            "last_invoice_date": billed_dt,
                            "next_invoice_date": sub._step_billing_date(billed_dt),
                        }
                    )
                    sub.order_line.filtered("recurring_invoice").write(
                        {"last_invoiced_date": billed_dt}
                    )
                continue
            invoices_by_order[sub.id] = moves
            if automatic and sub.payment_token_id:
                tx = self.env["payment.transaction"]
                try:
                    tx = sub._prepare_recurring_payment_transaction(moves)
                    tx.with_context(sale_subscription_invoice_cron=True)._charge_with_token()
                    if tx.state == "done":
                        moves.filtered(lambda m: m.state == "draft").action_post()
                        sub.pending_transaction = False
                        sub._update_recurring_invoice_dates(billed_dt)
                    elif tx.state in ("draft", "pending", "authorized"):
                        sub.pending_transaction = True
                    else:
                        sub.pending_transaction = False
                        sub.payment_exception = True
                        sub._notify_recurring_payment_error(tx)
                except Exception:
                    self.env["ir.cron"]._rollback_progress()
                    if tx:
                        sub.pending_transaction = tx.state not in ("done", "cancel")
                        sub.payment_exception = tx.state == "error"
                        if tx.state == "error":
                            sub._notify_recurring_payment_error(tx)
                    else:
                        moves.filtered(lambda m: m.state == "draft").unlink()
                        sub.payment_exception = True
                continue
            if automatic:
                moves.action_post()
                mail_tpl = sub.plan_id.invoice_mail_template_id
                if mail_tpl:
                    for mv in moves:
                        mail_tpl.send_mail(mv.id, force_send=False)
            sub._update_recurring_invoice_dates(billed_dt)
            created |= moves
        # R36.2 / R37: payment exception reset after automatic payment handling.
        batch_pending = any(sub.pending_transaction for sub in self)
        for sub in self:
            if not sub.payment_exception:
                continue
            sub_moves = invoices_by_order.get(sub.id, self.env["account.move"])
            non_draft = bool(sub_moves) and all(m.state != "draft" for m in sub_moves)
            if batch_pending or non_draft:
                sub.payment_exception = False
        for moves in invoices_by_order.values():
            created |= moves
        return created

    @api.model
    def _cron_recurring_create_invoice(self):
        today = fields.Date.context_today(self)
        due_domain = [
            ("is_subscription", "=", True),
            ("state", "=", "sale"),
            ("subscription_state", "=", ST_PROGRESS),
            ("next_invoice_date", "<=", today),
        ]
        due = self.search(due_domain)
        return due.with_context(sale_subscription_invoice_cron=True)._create_recurring_invoice(
            automatic=True
        )

    @api.model
    def _cron_subscription_expiration(self):
        today = fields.Date.context_today(self)
        sys_reason = self.env.ref(
            "sale_subscription.close_reason_auto_close", raise_if_not_found=False
        )
        reason_id = sys_reason.id if sys_reason else False
        ending_dom = [
            ("is_subscription", "=", True),
            ("subscription_state", "in", OPEN_SUB_STATES),
            ("end_date", "<=", today),
        ]
        for sub in self.search(ending_dom):
            sub.set_close(
                close_reason_id=sub.close_reason_id.id or reason_id,
                close_date=sub.end_date,
                skip_invoice_check=True,
            )
        overdue_dom = [
            ("is_subscription", "=", True),
            ("subscription_state", "=", ST_PROGRESS),
            ("plan_id.auto_close_limit", ">", 0),
            ("next_invoice_date", "<", today),
        ]
        for sub in self.search(overdue_dom):
            if sub.next_invoice_date <= today - timedelta(days=sub.plan_id.auto_close_limit):
                sub.set_close(close_reason_id=reason_id, close_date=today, skip_invoice_check=True)
        return True

    @api.model
    def _cron_recurring_send_payment_reminder(self):
        mail_tpl = self.env.ref(
            "sale_subscription.mail_template_payment_reminder", raise_if_not_found=False
        )
        if not mail_tpl:
            return False
        err_dom = [
            ("is_subscription", "=", True),
            ("subscription_state", "=", ST_PROGRESS),
            ("payment_exception", "=", True),
        ]
        for sub in self.search(err_dom):
            mail_tpl.send_mail(sub.id, force_send=False)
        return True

    @api.model
    def _cron_update_kpi(self):
        live = self.search(
            [("is_subscription", "=", True), ("subscription_state", "in", OPEN_SUB_STATES)]
        )
        live._calc_is_closing()
        live._calc_runtime_flags()
        return True
