// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only

import { Component, proxy, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

export class PushVisitorDomainField extends Component {
    static template = "social_push_notifications.PushVisitorDomainField";

    props = useProps(standardFieldProps);

    state = proxy({ editing: false, draft: "" });

    get domainValue() {
        return this.props.record.data[this.props.name] || "";
    }

    get summary() {
        const value = String(this.domainValue || "");
        if (value.includes("has_push_notifications")) {
            return "Push notifications enabled";
        }
        return value || "All visitors";
    }

    get count() {
        return this.props.record.data.push_notifications_visitor_count || 0;
    }

    toggleEdit() {
        if (this.props.readonly) {
            return;
        }
        this.state.draft = this.domainValue;
        this.state.editing = !this.state.editing;
    }

    onInput(ev) {
        this.state.draft = ev.target.value;
    }

    async onApply() {
        await this.props.record.update({ [this.props.name]: this.state.draft });
        this.state.editing = false;
    }

    onCancel() {
        this.state.editing = false;
    }
}

export const pushVisitorDomainField = {
    component: PushVisitorDomainField,
    supportedTypes: ["char", "text"],
};

registry.category("fields").add("push_visitor_domain", pushVisitorDomainField);
