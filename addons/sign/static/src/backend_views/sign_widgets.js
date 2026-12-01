// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

export class SignRequestItemsKanbanField extends Component {
    static template = "sign.SignRequestItemsKanbanField";
    props = useProps(standardFieldProps);

    get signers() {
        const val = this.props.record.data[this.props.name];
        return Array.isArray(val) ? val : [];
    }
}

export class SignRequestSignersPillsField extends Component {
    static template = "sign.SignRequestSignersPillsField";
    props = useProps(standardFieldProps);

    get signers() {
        const val = this.props.record.data[this.props.name];
        return Array.isArray(val) ? val : [];
    }
}

registry.category("fields").add("sign_request_items_kanban", {
    component: SignRequestItemsKanbanField,
    supportedTypes: ["json"],
});

registry.category("fields").add("sign_request_signers_pills", {
    component: SignRequestSignersPillsField,
    supportedTypes: ["json"],
});
