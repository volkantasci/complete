// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

export class SubscriptionPlanSelector extends Interaction {
    static selector = ".o_wsale_product_page";

    dynamicContent = {
        _root: {
            "t-on-change": this.onRootChange,
        },
    };

    onRootChange(ev) {
        if (!ev.target?.matches?.(".on_change_plan_table")) {
            return;
        }
        const input = ev.target;
        const container = input.closest(".o_wsale_product_page, #product_details, .js_product") || this.el;
        const isOneTime = input.name === "subscription_one_time";
        const planInputs = container.querySelectorAll('input[type="radio"][name="subscription_plan_id"]');
        const oneTimeInput = container.querySelector('input[type="radio"][name="subscription_one_time"]');

        if (isOneTime) {
            for (const radio of planInputs) {
                radio.checked = false;
                radio.closest(".o_sub_plan_row")?.classList.remove("is-selected");
            }
        } else {
            if (oneTimeInput) {
                oneTimeInput.checked = false;
            }
            for (const radio of planInputs) {
                radio.closest(".o_sub_plan_row")?.classList.toggle("is-selected", radio === input);
            }
        }

        const selectedPlanId = isOneTime ? "" : input.value || "";
        const ctaButtons = container.querySelectorAll('button[name="add_to_cart"]');
        for (const btn of ctaButtons) {
            btn.dataset.subscriptionPlanId = selectedPlanId;
        }
    }
}

registry
    .category("public.interactions")
    .add("website_sale_subscription.change_product_price", SubscriptionPlanSelector);
