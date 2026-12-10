// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";
import wSaleUtils from "@website_sale/js/website_sale_utils";
import { revealTimezoneMismatchHints } from "../js/rental_date_utils";

export class RentalCartSummary extends Interaction {
    static selector = "#cart_rental_period";

    dynamicContent = {
        _root: {
            "t-on-rental_period_changed": this.onRentalPeriodChanged,
        },
    };

    start() {
        revealTimezoneMismatchHints(document);
    }

    async onRentalPeriodChanged(ev) {
        const { startDate, endDate, revert, accept } = ev.detail || {};
        if (!startDate || !endDate) {
            return;
        }
        const response = await this.waitFor(
            rpc("/shop/cart/update_renting", {
                start_date: startDate,
                end_date: endDate,
            })
        );
        if (response.warning) {
            revert?.(response.warning);
            return;
        }
        accept?.();
        if (response.values && Object.keys(response.values).length) {
            wSaleUtils.updateCartNavBar(response.values);
        }
    }
}

export class CheckoutRentalTimezoneHint extends Interaction {
    static selector = ".o_wsale_checkout_rental_period";

    start() {
        revealTimezoneMismatchHints(this.el);
    }
}

registry
    .category("public.interactions")
    .add("website_sale_renting.cart_summary", RentalCartSummary);
registry
    .category("public.interactions")
    .add("website_sale_renting.checkout_tz_hint", CheckoutRentalTimezoneHint);
