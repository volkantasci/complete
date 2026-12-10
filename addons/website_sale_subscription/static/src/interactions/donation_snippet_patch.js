// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { patch } from "@web/core/utils/patch";
import { renderToElement } from "@web/core/utils/render";
import { DonationSnippet as BaseDonationSnippet } from "@website_sale/snippets/s_donation/donation_snippet";

const SELECTOR_DONATE_BTN = ".s_donation_donate_btn";
const SELECTOR_RECURRENCE = ".o_donation_recurrence_select";

const donationRecurrencePatch = {
    start() {
        super.start(...arguments);
        const plans = this.donationInfo?.plans;
        const donateBtn = this.el.querySelector(SELECTOR_DONATE_BTN);
        if (!plans?.length || !donateBtn || this.el.querySelector(SELECTOR_RECURRENCE)) {
            return;
        }
        const selectEl = renderToElement("donation.recurrenceSelect", { plans });
        this.insert(selectEl, donateBtn, "beforebegin");
    },

    _getDonationCartParams(amount) {
        const params = super._getDonationCartParams(amount);
        const selected = this.el.querySelector(SELECTOR_RECURRENCE)?.value;
        const planId = selected ? Number.parseInt(selected, 10) : 0;
        const info = this.donationInfo || {};
        const tmplId = info.recurring_product_template_id;
        const variantId = info.recurring_product_id;
        if (planId && variantId) {
            return Object.assign({}, params, {
                productTemplateId: tmplId,
                productId: variantId,
                plan_id: planId,
            });
        }
        return params;
    },
};

patch(BaseDonationSnippet.prototype, donationRecurrencePatch);
