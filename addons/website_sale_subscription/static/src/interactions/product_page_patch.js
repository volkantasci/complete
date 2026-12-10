// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { patch } from "@web/core/utils/patch";
import { renderToElement } from "@web/core/utils/render";
import { ProductPage } from "@website_sale/interactions/product_page";

function readSelectedPlanId(productEl) {
    const oneTimeChecked = productEl.querySelector(
        'input[type="radio"][name="subscription_one_time"]:checked'
    );
    if (oneTimeChecked) {
        return 0;
    }
    const checkedPlan = productEl.querySelector(
        'input[type="radio"][name="subscription_plan_id"]:checked'
    );
    if (checkedPlan?.value) {
        return parseInt(checkedPlan.value, 10) || 0;
    }
    const hiddenPlan = productEl.querySelector('input[type="hidden"][name="subscription_plan_id"]');
    if (hiddenPlan?.value) {
        return parseInt(hiddenPlan.value, 10) || 0;
    }
    const btnPlan = productEl.querySelector('button[name="add_to_cart"]')?.dataset?.subscriptionPlanId;
    return btnPlan ? parseInt(btnPlan, 10) || 0 : undefined;
}

patch(ProductPage.prototype, {
    _getOptionalCombinationInfoParams(product) {
        const params = super._getOptionalCombinationInfoParams(...arguments);
        const scope = product.querySelector(
            'input[name="subscription_plan_id"], input[name="subscription_one_time"]'
        )
            ? product
            : product.closest("#product_details, .o_wsale_product_page") || product;
        const planId = readSelectedPlanId(scope);
        if (planId !== undefined) {
            params.plan_id = planId;
        }
        return params;
    },

    async _onChangeCombination(ev, parent, combination, attributeValueImages) {
        await super._onChangeCombination(...arguments);
        if (!combination?.is_subscription) {
            return;
        }
        const activePlanId = combination.subscription_default_pricing_plan_id || 0;
        const ctaButtons = parent.querySelectorAll('button[name="add_to_cart"]');
        for (const btn of ctaButtons) {
            btn.dataset.subscriptionPlanId = activePlanId ? String(activePlanId) : "";
        }
        const existingWrapper = parent.querySelector(".o_wsale_subscription_pricing_wrapper");
        if (existingWrapper && combination.is_plan_possible) {
            const rendered = renderToElement(
                "website_sale_subscription.SubscriptionPricingTableSelect",
                { combination, activePlanId }
            );
            existingWrapper.replaceWith(rendered);
        }
    },
});
