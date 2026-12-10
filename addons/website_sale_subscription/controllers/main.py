# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.addons.website_sale.controllers.main import WebsiteSale
from odoo.http import request, route


class WebsiteSaleSubscriptionMain(WebsiteSale):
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

    def _get_shop_payment_values(self, order, **kwargs):
        values = super()._get_shop_payment_values(order, **kwargs)
        values["is_subscription"] = bool(
            order.is_subscription or order.subscription_id or order.plan_id
        )
        return values
