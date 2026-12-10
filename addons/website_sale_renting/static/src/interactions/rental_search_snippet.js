// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { redirect } from "@web/core/utils/urls";

export class RentalSearchSnippet extends Interaction {
    static selector = ".s_rental_search";

    dynamicContent = {
        ".o_rental_search_form": {
            "t-on-submit.prevent": this.onSubmit,
        },
    };

    start() {
        const isHourMode = this.el.dataset.timing === "hour";
        const timeRow = this.el.querySelector("#rental_time_selectors");
        if (timeRow) {
            timeRow.classList.toggle("d-none", !isHourMode);
        }
        const attrSelect = this.el.querySelector(".o_rental_search_attribute_select");
        if (attrSelect) {
            const hasAttr = Boolean(this.el.dataset.productAttributeId);
            attrSelect.classList.toggle("d-none", !hasAttr || attrSelect.options.length <= 1);
        }
    }

    onSubmit() {
        const params = new URLSearchParams();
        const startVal = this.el.querySelector('input[name="rental_start_date"]')?.value;
        const endVal = this.el.querySelector('input[name="rental_return_date"]')?.value;
        const attrVal = this.el.querySelector('select[name="attrib"]')?.value;
        if (startVal && endVal) {
            params.set("start_date", startVal);
            params.set("end_date", endVal);
        }
        params.set("rent_only", "true");
        if (attrVal) {
            params.set("attribute_values", attrVal);
        }
        redirect(`/shop?${params.toString()}`);
    }
}

registry
    .category("public.interactions")
    .add("website_sale_renting.rental_search_snippet", RentalSearchSnippet);
