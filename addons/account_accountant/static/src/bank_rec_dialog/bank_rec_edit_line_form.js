// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { onMounted } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { FormController } from "@web/views/form/form_controller";
import { formView } from "@web/views/form/form_view";

const FOCUS_FIELD_MAP = {
    balance: "edit_balance",
    account: "account_id",
    account_id: "account_id",
    tax: "tax_ids",
    taxes: "tax_ids",
    tax_ids: "tax_ids",
    analytic: "analytic_distribution",
    analytic_distribution: "analytic_distribution",
};

export class BankRecEditLineController extends FormController {
    setup() {
        super.setup();
        onMounted(() => {
            const requested = this.props.context?.bank_rec_focus_field || "balance";
            const fieldName = FOCUS_FIELD_MAP[requested] || requested || "edit_balance";
            const root = typeof this.rootRef === "function" ? this.rootRef() : document;
            if (!root) {
                return;
            }
            const input = root.querySelector(
                `[name="${fieldName}"] input, [name="${fieldName}"] textarea, [name="${fieldName}"] [contenteditable]`
            );
            const field = root.querySelector(`[name="${fieldName}"]`);
            const candidate = input || field;
            if (candidate && typeof candidate.focus === "function") {
                candidate.focus();
            }
        });
    }
}

export const bankRecEditLineFormView = {
    ...formView,
    Controller: BankRecEditLineController,
};

registry.category("views").add("bank_rec_edit_line_form", bankRecEditLineFormView);
