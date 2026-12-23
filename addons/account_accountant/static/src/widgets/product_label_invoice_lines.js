// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import {
    ProductLabelSectionAndNoteOne2Many,
    ProductLabelSectionAndNoteListRender,
} from "@account/components/product_label_section_and_note_o2m/product_label_section_and_note_field_o2m";
import { onPatched } from "@odoo/owl";
import { registry } from "@web/core/registry";

export class AccountInvoiceLineListRenderer extends ProductLabelSectionAndNoteListRender {
    setup() {
        super.setup();
        onPatched(() => this.revealProductColumnIfNeeded());
    }

    computeOptionalActiveFields() {
        const activeFields = super.computeOptionalActiveFields();
        if (this.hasProductLines()) {
            activeFields.product_id = true;
            activeFields.product_template_id = true;
        }
        return activeFields;
    }

    hasProductLines() {
        return (this.props.list?.records || []).some((rec) => {
            const product = rec?.data?.product_id;
            if (!product) {
                return false;
            }
            return Array.isArray(product) ? Boolean(product[0]) : Boolean(product.id);
        });
    }

    revealProductColumnIfNeeded() {
        if (!this.hasProductLines()) {
            return;
        }
        if (!this.optionalActiveFields.product_id) {
            this.optionalActiveFields.product_id = true;
        }
        if (!this.optionalActiveFields.product_template_id) {
            this.optionalActiveFields.product_template_id = true;
        }
    }
}

export class AccountInvoiceLineOne2Many extends ProductLabelSectionAndNoteOne2Many {
    static components = {
        ...ProductLabelSectionAndNoteOne2Many.components,
        ListRenderer: AccountInvoiceLineListRenderer,
    };
}

export const accountInvoiceLineOne2Many = {
    ...registry.category("fields").get("product_label_section_and_note_field_o2m"),
    component: AccountInvoiceLineOne2Many,
};

registry
    .category("fields")
    .add("account_invoice_line_product_label_o2m", accountInvoiceLineOne2Many);
