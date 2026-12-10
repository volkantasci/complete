// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { patch } from "@web/core/utils/patch";
import { renderToElement } from "@web/core/utils/render";
import { DonationSnippet } from "@website_sale/snippets/s_donation/donation_snippet";

patch(DonationSnippet.prototype, {
    start() {
        super.start(...arguments);
        const plans = this.donationInfo?.plans;
        const donateBtn = this.el.querySelector(".s_donation_donate_btn");
        if (!plans?.length || !donateBtn || this.el.querySelector(".o_donation_recurrence_select")) {
            return;
        }
        const selectEl = renderToElement("donation.recurrenceSelect", { plans });
        this.insert(selectEl, donateBtn, "beforebegin");
    },

    _getDonationCartParams(amount) {
        const params = super._getDonationCartParams(amount);
        const selected = this.el.querySelector(".o_donation_recurrence_select")?.value;
        const planId = selected ? parseInt(selected, 10) : 0;
        if (planId && this.donationInfo?.recurring_product_id) {
            return {
                ...params,
                productTemplateId: this.donationInfo.recurring_product_template_id,
                productId: this.donationInfo.recurring_product_id,
                plan_id: planId,
            };
        }
        return params;
    },
});
