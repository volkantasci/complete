// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { patch } from "@web/core/utils/patch";
import { ShopPage } from "@website_sale/interactions/shop_page";

patch(ShopPage.prototype, {
    _getSearchParams(form) {
        const searchParams = super._getSearchParams(form);
        const startVal =
            this.el.querySelector('.o_wsale_rental_shop_bar input[name="rental_start_date"]')?.value ||
            this.el.dataset.rentalStart;
        const endVal =
            this.el.querySelector('.o_wsale_rental_shop_bar input[name="rental_return_date"]')?.value ||
            this.el.dataset.rentalEnd;
        if (startVal && endVal) {
            searchParams.set("start_date", startVal);
            searchParams.set("end_date", endVal);
            searchParams.set("rent_only", "true");
        }
        return searchParams;
    },
});
