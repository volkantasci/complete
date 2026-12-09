// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { FloatField, floatField } from "@web/views/fields/float/float_field";

export class MrpPlmUpdateQty extends FloatField {
    get formattedValue() {
        const rendered = super.formattedValue;
        if (this.value > 0 && typeof rendered === "string" && !rendered.startsWith("+")) {
            return `+${rendered}`;
        }
        if (this.value > 0 && typeof rendered === "number") {
            return `+${rendered}`;
        }
        return rendered;
    }
}

export const mrpPlmUpdateQtyField = {
    ...floatField,
    component: MrpPlmUpdateQty,
    displayName: _t("Signed Quantity Delta"),
};

registry.category("fields").add("plm_upd_qty", mrpPlmUpdateQtyField);
