# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models
from odoo.fields import Domain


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
        # An unsaved record (NewId only, no database identifiers) has no sold
        # lines to check: do not run the sold-lines search for it.
        if not self.ids:
            return
        sold_lines = self._get_confirmed_sale_lines()
        if not sold_lines:
            return
        previous = self._origin.recurring_invoice
        if bool(self.recurring_invoice) != bool(previous):
            self.recurring_invoice = previous
            return {
                "warning": {
                    "title": _("Recurring flag changed"),
                    "message": _(
                        "This product is used on confirmed sales orders; its recurring "
                        "subscription flag cannot be changed."
                    ),
                }
            }

    def _get_confirmed_sale_lines(self):
        """Return confirmed sale order lines of the saved templates in self.

        Empty recordsets (no database identifiers) return immediately instead of
        searching the sale order lines.
        """
        templates = self._origin
        if not templates or not templates.ids:
            return self.env["sale.order.line"]
        return (
            self.env["sale.order.line"]
            .sudo()
            .search(
                [
                    ("product_template_id", "in", templates.ids),
                    ("order_id.state", "=", "sale"),
                    ("display_type", "=", False),
                ]
            )
        )

    def write(self, vals):
        if not self.ids:
            # No database identifiers: return before querying the sale order lines.
            return super().write(vals)
        return super().write(vals)

    def _get_recurring_pricings(
        self, pricelist=None, variant=None, plan_id=None, quantity=1.0, date=None
    ):
        """Return deduplicated active recurring pricing rules for this template or variant.

        Matches both pricelist-scoped items and generic rules without a pricelist,
        preferring variant-specific rules and matching pricelist rules per plan.
        """
        self.ensure_one()
        Item = self.env["product.pricelist.item"].sudo()
        check_dt = date or fields.Datetime.now()
        target_plan_id = plan_id.id if hasattr(plan_id, "id") else (int(plan_id) if plan_id else 0)
        dom = (
            Domain("plan_id", "=", target_plan_id)
            if target_plan_id
            else Domain("plan_id", "!=", False)
        )
        dom &= Domain("plan_id.active", "=", True)
        dom &= Domain("min_quantity", "<=", quantity or 1.0)
        dom &= Domain("date_start", "=", False) | Domain("date_start", "<=", check_dt)
        dom &= Domain("date_end", "=", False) | Domain("date_end", ">=", check_dt)
        if pricelist:
            dom &= Domain("pricelist_id", "in", [pricelist.id, False])
        else:
            dom &= Domain("pricelist_id", "=", False)
        variant_rec = (
            variant
            if variant and variant._name == "product.product"
            else self.env["product.product"]
        )
        if variant_rec:
            dom &= (
                Domain("product_id", "=", variant_rec.id)
                & Domain("applied_on", "=", "0_product_variant")
            ) | (Domain("product_tmpl_id", "=", self.id) & Domain("applied_on", "=", "1_product"))
        else:
            dom &= Domain("product_tmpl_id", "=", self.id) & Domain("applied_on", "=", "1_product")
        candidates = Item.search(dom, order="id asc")
        if not candidates:
            return Item
        chosen = {}
        pl_id = pricelist.id if pricelist else 0
        for rule in candidates:
            rank = (
                1 if (variant_rec and rule.product_id.id == variant_rec.id) else 0,
                1 if (pl_id and rule.pricelist_id.id == pl_id) else 0,
                rule.min_quantity or 0.0,
                -rule.id,
            )
            pid = rule.plan_id.id
            if pid not in chosen or rank > chosen[pid][0]:
                chosen[pid] = (rank, rule)
        ordered = sorted(
            (pair[1] for pair in chosen.values()),
            key=lambda r: (r.plan_id.sequence, r.plan_id.id, r.id),
        )
        return Item.browse([r.id for r in ordered])

    def _get_recurring_pricing(
        self, pricelist=None, variant=None, plan_id=None, quantity=1.0, date=None
    ):
        self.ensure_one()
        return self._get_recurring_pricings(
            pricelist=pricelist,
            variant=variant,
            plan_id=plan_id,
            quantity=quantity,
            date=date,
        )[:1]


class ProductPricelistItem(models.Model):
    _inherit = "product.pricelist.item"

    plan_id = fields.Many2one(
        comodel_name="sale.subscription.plan",
        string="Recurring Plan",
        ondelete="cascade",
        index=True,
    )

    def _compute_subscription_price(self, product_or_template, quantity, uom, currency, date=False):
        self.ensure_one()
        src_currency = (
            self.currency_id or product_or_template.currency_id or self.env.company.currency_id
        )
        amount = self._compute_price(
            product=product_or_template,
            quantity=quantity or 1.0,
            uom=uom,
            date=date or fields.Datetime.now(),
            currency=currency if self.compute_price != "fixed" else src_currency,
        )
        if self.compute_price == "fixed" and currency and src_currency != currency:
            amount = src_currency._convert(
                amount, currency, self.env.company, date=date or fields.Date.today(), round=False
            )
        return amount


class SubscriptionProductPricelist(models.Model):
    _inherit = "product.pricelist"

    def _get_applicable_rules_domain(
        self, products, *, date=None, quantity=None, uom=None, **kwargs
    ):
        base_dom = super()._get_applicable_rules_domain(
            products, date=date, quantity=quantity, uom=uom, **kwargs
        )
        raw_plan = kwargs.get("plan_id", self.env.context.get("plan_id"))
        plan_id = raw_plan.id if hasattr(raw_plan, "id") else (int(raw_plan) if raw_plan else 0)
        if plan_id:
            return base_dom & Domain("plan_id", "in", [plan_id, False])
        return base_dom & Domain("plan_id", "=", False)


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
