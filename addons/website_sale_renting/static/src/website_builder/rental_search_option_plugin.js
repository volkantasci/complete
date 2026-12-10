// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { BuilderAction } from "@html_builder/core/builder_action";
import { BaseOptionComponent } from "@html_builder/core/base_option_component";
import { Plugin } from "@html_editor/plugin";
import { registry } from "@web/core/registry";

export class RentalSearchOption extends BaseOptionComponent {
    static id = "rental_search_option";
    static selector = ".s_rental_search";
    static template = "website_sale_renting.RentalSearchOption";
}

registry.category("website-options").add(RentalSearchOption.id, RentalSearchOption);

export class SetRentalSearchTimingAction extends BuilderAction {
    static id = "setRentalSearchTiming";

    isApplied({ editingElement, value }) {
        return (editingElement.dataset.timing || "day") === value;
    }

    apply({ editingElement, value }) {
        editingElement.dataset.timing = value || "day";
        const timeRow = editingElement.querySelector("#rental_time_selectors");
        if (timeRow) {
            timeRow.classList.toggle("d-none", editingElement.dataset.timing !== "hour");
        }
    }
}

export class SetRentalSearchProductAttributeAction extends BuilderAction {
    static id = "setRentalSearchProductAttribute";

    getValue({ editingElement }) {
        const raw = editingElement.dataset.productAttributeId;
        return raw ? JSON.stringify({ id: parseInt(raw, 10) }) : "";
    }

    async apply({ editingElement, value }) {
        const parsed = value ? JSON.parse(value) : null;
        const selectEl = editingElement.querySelector(".o_rental_search_attribute_select");
        editingElement.dataset.productAttributeId = parsed?.id ? String(parsed.id) : "";
        if (!selectEl) {
            return;
        }
        selectEl.replaceChildren();
        const allOpt = document.createElement("option");
        allOpt.value = "";
        allOpt.textContent = "All";
        selectEl.appendChild(allOpt);
        if (!parsed?.id) {
            selectEl.classList.add("d-none");
            return;
        }
        const rows = await this.services.orm.searchRead(
            "product.attribute.value",
            [["attribute_id", "=", parsed.id]],
            ["id", "name"],
            { order: "sequence, id" }
        );
        for (const row of rows) {
            const opt = document.createElement("option");
            opt.value = `${parsed.id}-${row.id}`;
            opt.textContent = row.name;
            selectEl.appendChild(opt);
        }
        selectEl.classList.toggle("d-none", rows.length === 0);
    }
}

export class RentalSearchOptionPlugin extends Plugin {
    static id = "rentalSearchOption";

    resources = {
        builder_actions: {
            SetRentalSearchTimingAction,
            SetRentalSearchProductAttributeAction,
        },
    };
}

registry
    .category("website-plugins")
    .add(RentalSearchOptionPlugin.id, RentalSearchOptionPlugin);
