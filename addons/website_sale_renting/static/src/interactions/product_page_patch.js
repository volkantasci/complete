// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";
import { ProductPage } from "@website_sale/interactions/product_page";

patch(ProductPage.prototype, {
    setup() {
        super.setup(...arguments);
        this.dynamicContent = {
            ...this.dynamicContent,
            ".o_website_sale_daterange_picker": {
                "t-on-rental_period_changed": this._onRentalPeriodChanged.bind(this),
            },
        };
    },

    async _onRentalPeriodChanged(ev) {
        const pickerEl = ev.currentTarget;
        const detail = ev.detail || {};
        try {
            await this._getCombinationInfo(ev);
            detail.accept?.();
        } catch (err) {
            const msg = err?.data?.message || _t("Could not price the selected rental dates.");
            detail.revert?.(msg);
            pickerEl.dispatchEvent(new CustomEvent("rental_price_error", { bubbles: true }));
        }
    },

    _getOptionalCombinationInfoParams(product) {
        const params = super._getOptionalCombinationInfoParams(...arguments);
        const scope = product.querySelector('input[name="rental_start_date"]')
            ? product
            : product.closest("#product_details, .o_wsale_product_page") || product;
        const startVal = scope.querySelector('input[name="rental_start_date"]')?.value;
        const endVal = scope.querySelector('input[name="rental_return_date"]')?.value;
        if (startVal && endVal) {
            params.start_date = startVal;
            params.end_date = endVal;
        }
        return params;
    },

    async _onChangeCombination(ev, parent, combination, attributeValueImages) {
        await super._onChangeCombination(...arguments);
        if (!combination?.is_rental) {
            return;
        }
        const durEl = parent.querySelector(".o_rental_duration");
        const unitEl = parent.querySelector(".o_rental_unit");
        if (durEl) {
            durEl.textContent = combination.rental_duration > 1 ? `${combination.rental_duration} ` : "";
        }
        if (unitEl) {
            unitEl.textContent = combination.rental_unit || "";
        }
    },
});
