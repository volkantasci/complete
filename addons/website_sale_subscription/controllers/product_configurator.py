# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.addons.website_sale.controllers.product_configurator import (
    WebsiteSaleProductConfiguratorController,
)
from odoo.http import request, route


class WebsiteSaleSubscriptionProductConfigurator(WebsiteSaleProductConfiguratorController):
    @route()
    def website_sale_product_configurator_get_values(self, *args, **kwargs):
        result = super().website_sale_product_configurator_get_values(*args, **kwargs)
        if isinstance(result, dict):
            cart = request.cart
            result["locked_plan_id"] = cart.plan_id.id if (cart and cart.plan_id) else False
        return result
