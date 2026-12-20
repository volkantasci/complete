// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, t, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

export class AttachmentNumber extends Component {
    static template = "equity." + "AttachmentNumber";
    props = useProps({ ...standardFieldProps });

    get count() {
        return Number(this.props.record.data[this.props.name] || 0);
    }
}

registry.category("fields").add("attachment_number", {
    component: AttachmentNumber,
    supportedTypes: ["integer"],
});
