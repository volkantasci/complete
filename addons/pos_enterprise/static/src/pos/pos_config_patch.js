/* Copyright 2026 Complete contributors */
/* SPDX-License-Identifier: AGPL-3.0-only */

import { patch } from "@web/core/utils/patch";
import { PosConfig } from "@point_of_sale/app/models/pos_config";
import { DataServiceOptions } from "@point_of_sale/app/models/data_service_options";

patch(PosConfig.prototype, {
    get preparationCategories() {
        const set = new Set();
        for (const printer of this.preparation_printer_ids || []) {
            for (const categoryId of printer.product_categories_ids || []) {
                set.add(typeof categoryId === "object" ? categoryId.id : categoryId);
            }
        }
        return set;
    },
    get preparationDisplayCategories() { /* pdis */
        const set = new Set();
        for (const display of this.models["pos.prep.display"]?.getAll?.() || []) {
            for (const category of display.category_ids || []) {
                set.add(typeof category === "object" ? category.id : category);
            }
        }
        return new Set([...this.preparationCategories, ...set]);
    },
    get displayTrackingNumber() {
        return this.module_pos_restaurant;
    },
});

patch(DataServiceOptions.prototype, {
    get dynamicModels() {
        const models = super.dynamicModels; /* pdis */
        const extra = ["pos.prep.order", "pos.prep.line"];
        return [...new Set([...models, ...extra])];
    },
});
