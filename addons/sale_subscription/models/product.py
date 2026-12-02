# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class ProductTemplate(models.Model):
    _inherit = "product.template"

    recurring_invoice = fields.Boolean(
        default=False,
        string="Recurring",
        help="Mark this product as a recurring subscription item billed on a periodic plan.",
    )
    allow_one_time_sale = fields.Boolean(default=False, string="Allow One-Time Sale")
    allow_prorated_price = fields.Boolean(default=True, string="Prorated Mid-Cycle Pricing")
    subscription_rule_ids = fields.One2many(
        "product.pricelist.item",
        "product_tmpl_id",
        domain="[('plan_id', '!=', False)]",
        string="Subscription Pricing Rules",
    )

    @api.onchange("recurring_invoice")
    def _onchange_recurring_invoice_type(self):
        if self.recurring_invoice and self.type != "service":
            self.type = "service"


class ProductPricelistItem(models.Model):
    _inherit = "product.pricelist.item"

    plan_id = fields.Many2one(
        comodel_name="sale.subscription.plan",
        string="Recurring Plan",
        ondelete="cascade",
        index=True,
    )


class SaleOrderTemplate(models.Model):
    _inherit = "sale.order.template"

    is_subscription = fields.Boolean(
        string="Subscription Template",
        compute="_compute_is_subscription",
        store=True,
        readonly=False,
    )
    plan_id = fields.Many2one(
        comodel_name="sale.subscription.plan",
        string="Recurring Plan",
    )
    is_unlimited = fields.Boolean(
        string="Forever",
        default=True,
    )
    duration_value = fields.Integer(
        string="Contract Duration",
        default=1,
    )
    duration_unit = fields.Selection(
        selection=[
            ("week", "Weeks"),
            ("month", "Months"),
            ("year", "Years"),
        ],
        string="Duration Unit",
        default="year",
    )

    @api.depends("plan_id")
    def _compute_is_subscription(self):
        for tmpl in self:
            if tmpl.plan_id:
                tmpl.is_subscription = True
