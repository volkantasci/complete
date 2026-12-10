# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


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
        if self.order_id.is_subscription and self.recurring_invoice:
            vals["subscription_id"] = self.order_id.id
            vals["subscription_mrr"] = self.recurring_monthly
        return vals
