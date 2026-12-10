# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models
from odoo.exceptions import UserError

from .product_template import _coerce_plan_id


class SaleOrderWebsiteSubscription(models.Model):
    _inherit = "sale.order"

    def _recurring_cart_lines(self):
        return self.order_line.filtered(
            lambda ln: not ln.display_type and ln.product_id and ln.product_id.recurring_invoice
        )

    def _has_one_time_sale(self) -> bool:
        self.ensure_one()
        return bool(not self.plan_id and self._recurring_cart_lines())

    def set_open(self):
        churned_orders = self.filtered(lambda order: order.subscription_state == "6_churn")
        previous_fpos = {order.id: order.fiscal_position_id.id for order in churned_orders}
        outcome = super().set_open()
        reopened = churned_orders.filtered(lambda order: order.subscription_state == "3_progress")
        if reopened:
            self.env.add_to_compute(self._fields["fiscal_position_id"], reopened)
            changed = reopened.filtered(
                lambda order: order.fiscal_position_id.id != previous_fpos.get(order.id)
            )
            if changed:
                changed._recompute_taxes()
        return outcome

    def _cart_add(self, product_id, quantity=1.0, uom_id=None, **kwargs):
        raw_plan = kwargs.pop("plan_id", self.env.context.get("plan_id"))
        plan_id = _coerce_plan_id(raw_plan)
        variant = self.env["product.product"].browse(product_id).exists()
        if not (variant and variant.recurring_invoice):
            return super()._cart_add(product_id, quantity=quantity, uom_id=uom_id, **kwargs)
        tmpl = variant.product_tmpl_id
        if self._has_one_time_sale() and not tmpl.allow_one_time_sale:
            raise UserError(
                self.env._(
                    "'%(item)s' requires a recurring plan and cannot be combined with a one-time "
                    "purchase already in your cart. Place separate orders or empty your cart.",
                    item=tmpl.display_name,
                )
            )
        if self.plan_id:
            if plan_id and plan_id != self.plan_id.id:
                raise UserError(
                    self.env._(
                        "Your cart is already tied to the '%(plan)s' billing cycle. Order other "
                        "subscription plans separately or clear your cart.",
                        plan=self.plan_id.display_name,
                    )
                )
            matched = tmpl._get_recurring_pricing(
                pricelist=self.pricelist_id, variant=variant, plan_id=self.plan_id
            )
            if not matched:
                raise UserError(
                    self.env._(
                        "'%(item)s' has no pricing matching the '%(plan)s' cycle in your cart.",
                        item=tmpl.display_name,
                        plan=self.plan_id.display_name,
                    )
                )
            return super(
                SaleOrderWebsiteSubscription, self.with_context(plan_id=self.plan_id.id)
            )._cart_add(product_id, quantity=quantity, uom_id=uom_id, **kwargs)
        if plan_id:
            if self._has_one_time_sale():
                raise UserError(
                    self.env._(
                        "Switch to a separate checkout or clear your one-time item before starting "
                        "a recurring billing cycle."
                    )
                )
            matched = tmpl._get_recurring_pricing(
                pricelist=self.pricelist_id, variant=variant, plan_id=plan_id
            )
            if not matched:
                raise UserError(
                    self.env._(
                        "No active subscription pricing matches the selected cycle for '%(item)s'.",
                        item=tmpl.display_name,
                    )
                )
            self.plan_id = matched.plan_id
            return super(
                SaleOrderWebsiteSubscription, self.with_context(plan_id=matched.plan_id.id)
            )._cart_add(product_id, quantity=quantity, uom_id=uom_id, **kwargs)
        if not tmpl.allow_one_time_sale:
            matched = tmpl._get_recurring_pricing(pricelist=self.pricelist_id, variant=variant)
            if not matched:
                raise UserError(
                    self.env._(
                        "No subscription pricing rule is configured for '%(item)s'.",
                        item=tmpl.display_name,
                    )
                )
            self.plan_id = matched.plan_id
            return super(
                SaleOrderWebsiteSubscription, self.with_context(plan_id=matched.plan_id.id)
            )._cart_add(product_id, quantity=quantity, uom_id=uom_id, **kwargs)
        return super()._cart_add(product_id, quantity=quantity, uom_id=uom_id, **kwargs)

    def _verify_cart_after_update(self):
        super()._verify_cart_after_update()
        if self.plan_id and not self.order_line.filtered(
            lambda ln: not ln.display_type and ln.recurring_invoice
        ):
            self.plan_id = False
            self.is_subscription = False
