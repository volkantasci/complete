/* Copyright 2026 Complete contributors */
/* SPDX-License-Identifier: AGPL-3.0-only */

import { Component, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

export function formatDurationTime(value) {
    if (value === false || value === null || value === undefined) {
        return "";
    }
    const seconds = Math.trunc(Number(value));
    if (Number.isNaN(seconds) || seconds < 0) {
        return "";
    }
    const hours = Math.floor(seconds / 3600);
    const minutes = Math.floor((seconds % 3600) / 60);
    const remaining = seconds % 60;
    const parts = [];
    if (hours) {
        parts.push(`${hours}h`);
    }
    if (minutes) {
        parts.push(`${minutes}m`);
    }
    if (remaining || !parts.length) {
        parts.push(`${remaining}s`);
    }
    return parts.join(" ");
}

export class DurationField extends Component { /* pdis */
    static template = "pos_enterprise.DurationField"; /* pdis */
    props = useProps({ ...standardFieldProps });

    get value() {
        return this.props.record.data[this.props.name];
    }

    get formatted() {
        return formatDurationTime(this.value);
    }
}

export const durationField = { /* pdis */
    component: DurationField,
    displayName: "Duration",
    supportedTypes: ["integer", "float"],
};

registry.category("fields").add("duration_time", durationField); /* pdis */
registry.category("formatters").add("duration_time", (value) => formatDurationTime(value));
