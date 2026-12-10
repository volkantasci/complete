// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { patch } from "@web/core/utils/patch";
import { AddToCart } from "@website_sale/interactions/add_to_cart";

patch(AddToCart.prototype, {
    _getOptionalParams(el) {
        const params = super._getOptionalParams(el);
        const scope = el.querySelector(
            'input[name="subscription_plan_id"], input[name="subscription_one_time"]'
        )
            ? el
            : el.closest("#product_details, .o_wsale_product_page") || el;
        const oneTimeChecked = scope.querySelector(
            'input[type="radio"][name="subscription_one_time"]:checked'
        );
        if (oneTimeChecked) {
            params.plan_id = false;
            return params;
        }
        const checkedRadio = scope.querySelector(
            'input[type="radio"][name="subscription_plan_id"]:checked'
        );
        if (checkedRadio?.value) {
            params.plan_id = parseInt(checkedRadio.value, 10);
            return params;
        }
        const hiddenPlan = scope.querySelector('input[type="hidden"][name="subscription_plan_id"]');
        if (hiddenPlan?.value) {
            params.plan_id = parseInt(hiddenPlan.value, 10);
            return params;
        }
        const btnPlan = scope.querySelector('button[name="add_to_cart"]')?.dataset
            ?.subscriptionPlanId;
        if (btnPlan) {
            params.plan_id = parseInt(btnPlan, 10);
        }
        return params;
    },
});
