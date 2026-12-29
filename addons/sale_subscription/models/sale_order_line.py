# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import api, fields, models
from odoo.tools import float_round

PRORATION_PRECISION = "Discount"


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    display_type = fields.Selection(
        selection_add=[("subscription_discount", "Subscription Discount")],
        ondelete={"subscription_discount": "cascade"},
    )
    recurring_invoice = fields.Boolean(
        string="Recurring Line",
        compute="_compute_recurring_invoice",
        store=True,
        readonly=False,
    )
    recurring_monthly = fields.Monetary(
        string="Monthly Recurring",
        currency_field="currency_id",
        compute="_compute_recurring_monthly",
        store=True,
    )
    parent_line_id = fields.Many2one(
        comodel_name="sale.order.line",
        string="Parent Subscription Line",
        compute="_compute_parent_line_id",
        store=True,
        readonly=False,
        copy=False,
    )
    subscription_plan_id = fields.Many2one(
        related="order_id.plan_id",
        string="Subscription Plan",
    )
    last_invoiced_date = fields.Date(
        string="Last Invoiced Date",
        copy=False,
    )

    @api.depends("product_id", "product_id.recurring_invoice", "display_type")
    def _compute_recurring_invoice(self):
        for line in self:
            if line.display_type:
                line.recurring_invoice = False
            elif line.product_id:
                line.recurring_invoice = bool(line.product_id.recurring_invoice)
            else:
                line.recurring_invoice = False

    @api.depends(
        "recurring_invoice",
        "display_type",
        "price_subtotal",
        "order_id.plan_id",
        "order_id.plan_id.billing_period_value",
        "order_id.plan_id.billing_period_unit",
    )
    def _compute_recurring_monthly(self):
        for line in self:
            if line.display_type or not line.recurring_invoice:
                line.recurring_monthly = 0.0
                continue
            plan = line.order_id.plan_id
            factor = plan._monthly_factor() if plan else 1.0
            line.recurring_monthly = line.currency_id.round(line.price_subtotal * factor)

    @api.depends(
        "order_id",
        "order_id.subscription_id",
        "order_id.subscription_state",
        "product_id",
        "product_uom_id",
        "product_uom_qty",
        "price_unit",
        "name",
        "display_type",
        "recurring_invoice",
    )
    def _compute_parent_line_id(self):
        """Keep each upsell line linked to its own parent line (R32).

        A line keeps its current parent when that parent is still a matching
        candidate (same product, unit, rounded price, plan, currency and name
        key); the kept parent is removed from the candidate stack. A line without
        a parent (or whose parent is no longer a candidate) takes the first
        remaining candidate (FIFO).
        """
        for order in self.order_id:
            order_lines = order.order_line.filtered(lambda ln: not ln.display_type)
            base_sub = order.subscription_id
            compute_lines = self.filtered(lambda ln, order=order: ln.order_id == order)
            if not base_sub or order.subscription_state != "7_upsell":
                compute_lines.parent_line_id = False
                continue
            candidate_lines = base_sub.order_line.filtered(lambda ln: not ln.display_type)
            available = list(candidate_lines)
            by_key = {}
            for cand in candidate_lines:
                key = self._upsell_parent_key(
                    cand, cand.order_id.plan_id, cand.order_id.currency_id
                )
                by_key.setdefault(key, []).append(cand)
            for line in order_lines:
                if not line.recurring_invoice:
                    if line in compute_lines:
                        line.parent_line_id = False
                    continue
                key = self._upsell_parent_key(line, order.plan_id, order.currency_id)
                matching = [cand for cand in by_key.get(key, []) if cand in available]
                current = line.parent_line_id
                if line in compute_lines:
                    if current and current in matching:
                        chosen = current
                    else:
                        chosen = matching[0] if matching else False
                    if chosen:
                        available.remove(chosen)
                    line.parent_line_id = chosen or False
                elif current and current in available:
                    available.remove(current)

    @api.model
    def _upsell_parent_key(self, line, plan, order_currency):
        currency = line.currency_id or order_currency
        rounded_price = currency.round(line.price_unit or 0.0) if currency else line.price_unit
        return (
            line.product_id.id or False,
            line.product_uom_id.id or False,
            rounded_price,
            line.name or "",
            plan.id if plan else False,
            order_currency.id if order_currency else False,
        )

    def _is_subscription_upsell_line(self):
        return bool(
            self.order_id.subscription_state == "7_upsell"
            and self.order_id.subscription_id
            and not self.display_type
            and self.recurring_invoice
        )

    @api.model
    def _combine_prorated_discount(self, prorate_pct, parent_discount):
        combined = (prorate_pct or 0.0) + (parent_discount or 0.0) * (
            1.0 - (prorate_pct or 0.0) / 100.0
        )
        precision = self.env["decimal.precision"].precision_get(PRORATION_PRECISION)
        return float_round(combined, precision_digits=precision)

    def _get_subscription_upsell_discount(self):
        """Combined proration and parent-line discount, rounded to Discount precision (R31.1)."""
        self.ensure_one()
        order = self.order_id
        base_sub = order.subscription_id
        parent = self.parent_line_id
        disc_pct = self._get_subscription_upsell_prorate_pct(base_sub)
        if not (self.product_id and self.product_id.allow_prorated_price):
            disc_pct = 0.0
        return self._combine_prorated_discount(disc_pct, parent.discount if parent else 0.0)

    def _get_subscription_upsell_prorate_pct(self, base_sub):
        """Period ratio of the upsell: elapsed fraction of the billing period (R31.1).

        Uses the upsell order's own start date and plan so a plan or start-date
        change on the draft/sent upsell updates the prorated discount (R31.2).
        """
        self.ensure_one()
        order = self.order_id
        anchor = order.start_date or fields.Date.context_today(order)
        next_inv = order.next_invoice_date or (base_sub.next_invoice_date if base_sub else False)
        if not next_inv:
            return 0.0
        plan = order.plan_id or (base_sub.plan_id if base_sub else False)
        if plan:
            span = max((anchor + plan._billing_relativedelta() - anchor).days, 1)
        else:
            cycle_start = (
                (base_sub.last_invoice_date or base_sub.start_date) if base_sub else False
            )
            span = max((next_inv - (cycle_start or anchor)).days, 1)
        left = max((next_inv - anchor).days, 0)
        ratio = (1.0 - left / float(span)) * 100.0
        return max(0.0, min(100.0, ratio))
    @api.depends(
        "product_id",
        "product_uom_id",
        "product_uom_qty",
        "parent_line_id",
        "parent_line_id.discount",
        "order_id.subscription_state",
        "order_id.subscription_id",
    )
    def _compute_discount(self):
        upsell_lines = self.filtered(lambda line: line._is_subscription_upsell_line())
        super(SaleOrderLine, self - upsell_lines)._compute_discount()
        for line in upsell_lines:
            line.discount = line._get_subscription_upsell_discount()

    def _recompute_subscription_upsell_discount(self):
        """Recompute the prorated discount of recurring upsell lines (R31.2)."""
        upsell_lines = self.filtered(
            lambda line: line._is_subscription_upsell_line() and not line.display_type
        )
        if upsell_lines:
            upsell_lines._compute_discount()

    def _get_pricelist_price(self):
        self.ensure_one()
        hdr = self.order_id
        if hdr.plan_id and self.product_id and self.product_id.recurring_invoice:
            rule = self.product_id.product_tmpl_id._get_recurring_pricing(
                pricelist=hdr.pricelist_id,
                variant=self.product_id,
                plan_id=hdr.plan_id,
                quantity=self.product_uom_qty or 1.0,
                date=hdr.date_order,
            )
            if rule:
                currency = hdr.currency_id or self.currency_id or hdr.company_id.currency_id
                return rule._compute_subscription_price(
                    self.product_id.with_context(**self._get_product_price_context()),
                    self.product_uom_qty or 1.0,
                    self.product_uom_id or self.product_id.uom_id,
                    currency,
                    date=hdr.date_order,
                )
        return super()._get_pricelist_price()

    def _prepare_invoice_line(self, **optional_values):
        vals = super()._prepare_invoice_line(**optional_values)
        order = self.order_id
        if order.is_subscription and self.recurring_invoice:
            vals["subscription_id"] = order.id
            vals["subscription_mrr"] = self.recurring_monthly
        # R29.3: deferred invoicing-period dates only for recurring subscription lines.
        if order.is_subscription or order.subscription_state == "7_upsell":
            start_dt = end_dt = False
            if self.recurring_invoice:
                start_dt = order.next_invoice_date or order.start_date
                if start_dt:
                    end_dt = order._step_billing_date(start_dt) - timedelta(days=1)
                    if end_dt < start_dt:
                        start_dt = end_dt = False
            vals["deferred_start_date"] = start_dt
            vals["deferred_end_date"] = end_dt
        return vals
