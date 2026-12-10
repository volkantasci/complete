# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.addons.website_sale.controllers.variant import WebsiteSaleVariantController
from odoo.http import request, route

from ..models.product_template import _coerce_plan_id


class WebsiteSaleSubscriptionVariant(WebsiteSaleVariantController):
    @route()
    def get_combination_info_website(
        self, product_template_id, product_id, combination, add_qty, uom_id=None, **kwargs
    ):
        has_plan_arg = "plan_id" in kwargs
        plan_id = _coerce_plan_id(kwargs.get("plan_id"))
        if has_plan_arg:
            request.update_context(plan_id=plan_id or False)
        info = super().get_combination_info_website(
            product_template_id, product_id, combination, add_qty, uom_id=uom_id, **kwargs
        )
        if info.get("is_subscription"):
            info["is_combination_possible"] = bool(
                info.get("is_combination_possible") and info.get("is_plan_possible")
            )
            cart_locked = bool(request.cart and request.cart.plan_id)
            if info.get("allow_one_time_sale") and not plan_id and not cart_locked:
                info["is_combination_possible"] = True
                info.pop("subscription_default_pricing_plan_id", None)
                info.pop("subscription_default_pricing_price", None)
                info["temporal_unit_display"] = ""
        return info
