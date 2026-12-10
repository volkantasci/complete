# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.addons.website_sale.controllers import main as ws_main
from odoo.http import request, route


class SubscriptionShopController(ws_main.WebsiteSale):
    @route()
    def shop(self, page=0, category=None, search="", min_price=0.0, max_price=0.0, **post):
        cart = request.cart
        if cart and cart.plan_id:
            request.update_context(plan_id=cart.plan_id.id)
        return super().shop(
            page=page,
            category=category,
            search=search,
            min_price=min_price,
            max_price=max_price,
            **post,
        )

    def _get_shop_payment_values(self, order, **extra_kwargs):
        values = super()._get_shop_payment_values(order, **extra_kwargs)
        values["is_subscription"] = any(
            (order.is_subscription, order.subscription_id, order.plan_id)
        )
        return values
