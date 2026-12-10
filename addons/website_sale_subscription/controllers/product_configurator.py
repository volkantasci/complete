# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.addons.website_sale.controllers.product_configurator import (
    WebsiteSaleProductConfiguratorController,
)
from odoo.http import request, route


class SubscriptionProductConfiguratorController(WebsiteSaleProductConfiguratorController):
    @route()
    def website_sale_product_configurator_get_values(self, *args, **extra_params):
        parent_get_values = super().website_sale_product_configurator_get_values
        payload = parent_get_values(*args, **extra_params)
        if isinstance(payload, dict):
            active_cart = request.cart
            payload["locked_plan_id"] = (
                active_cart.plan_id.id if (active_cart and active_cart.plan_id) else False
            )
        return payload
