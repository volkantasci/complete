# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.addons.website_sale.controllers import cart as ws_cart
from odoo.http import request, route

from ..models.product_template import _coerce_plan_id


def _resolve_cart_conflict_message(env, cart, product):
    if not (product and product.recurring_invoice and cart):
        return None
    if cart._has_one_time_sale() and not product.allow_one_time_sale:
        return env._(
            "'%(item)s' is only sold as a recurring subscription and cannot share a cart "
            "with a one-time item. Finish checkout separately or clear your cart.",
            item=product.display_name,
        )
    if cart.plan_id:
        return env._(
            "'%(item)s' does not match the '%(plan)s' subscription cycle currently in your "
            "cart. Checkout separately or empty your cart first.",
            item=product.display_name,
            plan=cart.plan_id.display_name,
        )
    return None


class SubscriptionCartController(ws_cart.Cart):
    @route()
    def add_to_cart(
        self,
        product_template_id,
        product_id,
        quantity,
        uom_id=None,
        product_custom_attribute_values=None,
        no_variant_attribute_value_ids=None,
        linked_products=None,
        **kwargs,
    ):
        plan_id = _coerce_plan_id(kwargs.get("plan_id"))
        if plan_id:
            request.update_context(plan_id=plan_id)
        return super().add_to_cart(
            product_template_id,
            product_id,
            quantity,
            uom_id=uom_id,
            product_custom_attribute_values=product_custom_attribute_values,
            no_variant_attribute_value_ids=no_variant_attribute_value_ids,
            linked_products=linked_products,
            **kwargs,
        )

    def _get_product_user_error(self, product):
        conflict_message = _resolve_cart_conflict_message(self.env, request.cart, product)
        if conflict_message is not None:
            return conflict_message
        parent_message = super()._get_product_user_error(product)
        return parent_message
