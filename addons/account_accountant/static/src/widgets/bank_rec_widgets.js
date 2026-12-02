// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, markup, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";

export class ApplyAmountHtmlField extends Component {
    static template = "account_accountant.ApplyAmountHtmlField";
    props = useProps();

    get safeHtml() {
        const raw = this.props.record.data[this.props.name];
        return raw ? markup(raw) : "";
    }

    async onClick(ev) {
        const btn = ev.target.closest(".o_apply_amount_btn");
        if (!btn) {
            return;
        }
        ev.preventDefault();
        const val = parseFloat(btn.dataset.amount);
        if (!Number.isNaN(val)) {
            await this.props.record.update({ edit_balance: val });
        }
    }
}

registry.category("fields").add("apply_amount_html", {
    component: ApplyAmountHtmlField,
    supportedTypes: ["html", "char"],
});

export class FormattedTransactionDetailsField extends Component {
    static template = "account_accountant.FormattedTransactionDetailsField";
    props = useProps();

    get pairs() {
        const val = this.props.record.data[this.props.name];
        if (!val || typeof val !== "object") {
            return [];
        }
        return Object.entries(val).map(([k, v]) => ({ key: k, value: String(v ?? "") }));
    }
}

registry.category("fields").add("formatted_transaction_details", {
    component: FormattedTransactionDetailsField,
    supportedTypes: ["json", "text", "char"],
});

export class BankRecListMany2oneMultiId extends Component {
    static template = "account_accountant.BankRecListMany2oneMultiId";
    props = useProps();

    get label() {
        const val = this.props.record.data[this.props.name];
        if (Array.isArray(val)) {
            return val[1] || "";
        }
        return val?.display_name || val || "";
    }
}

registry.category("fields").add("bank_rec_list_many2one_multi_id", {
    component: BankRecListMany2oneMultiId,
    supportedTypes: ["many2one"],
});

registry.category("actions").add("bank_rec_reload_reconciled_lines", async (env) => {
    env.bus.trigger("BANK_REC:RELOAD");
});
