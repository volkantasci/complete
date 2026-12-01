// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { registry } from "@web/core/registry";
import {
    Many2ManyTagsField,
    many2ManyTagsField,
} from "@web/views/fields/many2many_tags/many2many_tags_field";

export class HelpdeskSlaMany2ManyTagsField extends Many2ManyTagsField {
    static template = "helpdesk.HelpdeskSlaMany2ManyTagsField";

    get slaTags() {
        const list = this.props.record.data[this.props.name];
        if (!list || !list.records) {
            return [];
        }
        return list.records.map((record) => ({
            id: record.id,
            text: record.data.display_name || "",
            status: record.data.status || "ongoing",
            color: record.data.color || 0,
        }));
    }
}

export const helpdeskSlaMany2ManyTagsField = {
    ...many2ManyTagsField,
    component: HelpdeskSlaMany2ManyTagsField,
    supportedTypes: ["one2many", "many2many"],
    relatedFields: ({ options }) => {
        const fields = [
            { name: "display_name", type: "char" },
            { name: "status", type: "selection" },
            { name: "color", type: "integer" },
        ];
        if (options && options.color_field && options.color_field !== "color") {
            fields.push({ name: options.color_field, type: "integer" });
        }
        return fields;
    },
};

registry.category("fields").add("helpdesk_sla_many2many_tags", helpdeskSlaMany2ManyTagsField);
