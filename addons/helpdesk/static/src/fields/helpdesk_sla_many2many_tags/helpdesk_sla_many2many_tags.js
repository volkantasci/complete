// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { t, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { BadgeTag } from "@web/core/tags_list/badge_tag";
import {
    Many2ManyTagsField,
    many2ManyTagsField,
    many2ManyTagsFieldProps,
} from "@web/views/fields/many2many_tags/many2many_tags_field";

export class HelpdeskSlaMany2ManyTagsField extends Many2ManyTagsField {
    static template = "helpdesk.HelpdeskSlaMany2ManyTagsField";
    static components = { BadgeTag };

    props = useProps({
        ...many2ManyTagsFieldProps,
        color: t.number().optional(0),
    });

    get slaTags() {
        const list = this.props.record.data[this.props.name];
        if (!list || !list.records) {
            return [];
        }
        return list.records.map((record) => ({
            id: record.id,
            text: record.data.display_name || "",
            status: record.data.status || "ongoing",
            color: this.tagColor(record),
        }));
    }

    tagColor(record) {
        const colorField = this.props.colorField || "color";
        const raw = record.data[colorField];
        const parsed = Number(raw);
        if (Number.isFinite(parsed) && parsed > 0) {
            return parsed;
        }
        const fallback = Number(this.props.color ?? 0);
        return Number.isFinite(fallback) && fallback > 0 ? fallback : 0;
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
    extractProps(fieldInfo, dynamicInfo) {
        const props = many2ManyTagsField.extractProps(fieldInfo, dynamicInfo);
        const options = fieldInfo.options || {};
        if (options.color !== undefined && options.color !== "") {
            props.color = Number(options.color);
        }
        return props;
    },
};

registry.category("fields").add("helpdesk_sla_many2many_tags", helpdeskSlaMany2ManyTagsField);
