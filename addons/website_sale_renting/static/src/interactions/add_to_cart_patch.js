// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { patch } from "@web/core/utils/patch";
import { AddToCart } from "@website_sale/interactions/add_to_cart";

patch(AddToCart.prototype, {
    _getOptionalParams(el) {
        const params = super._getOptionalParams(el);
        const scope = el.querySelector('input[name="rental_start_date"]')
            ? el
            : el.closest("#product_details, .o_wsale_product_page") || el;
        const startVal = scope.querySelector('input[name="rental_start_date"]')?.value;
        const endVal = scope.querySelector('input[name="rental_return_date"]')?.value;
        if (startVal && endVal) {
            params.start_date = startVal;
            params.end_date = endVal;
        }
        return params;
    },
});
