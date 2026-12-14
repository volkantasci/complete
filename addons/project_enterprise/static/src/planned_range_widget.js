// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/**
 * Read-only "start → stop" text rendering of a planned window, used inside the
 * Gantt and Map popovers where date pickers would be too heavy.
 */
import { Component, t, useProps } from "@odoo/owl";
import { deserializeDateTime, toLocaleDateTimeString } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

export class PlannedRangeField extends Component {
    static template = "project_enterprise.PlannedRangeField";
    props = useProps({
        ...standardFieldProps,
        endField: t.string().optional(),
    });

    _formatValue(value) {
        if (!value) {
            return "";
        }
        if (typeof value === "object" && typeof value.toFormat === "function") {
            return toLocaleDateTimeString(value);
        }
        const dt = deserializeDateTime(value);
        return dt ? toLocaleDateTimeString(dt) : String(value);
    }

    get rangeText() {
        const data = this.props.record?.data || {};
        const beginText = this._formatValue(data[this.props.name]);
        const endName = this.props.endField || "date_deadline";
        const endText = this._formatValue(data[endName]);
        if (beginText && endText) {
            return `${beginText} → ${endText}`;
        }
        return beginText || endText || "";
    }
}

export const plannedRangeField = {
    component: PlannedRangeField,
    displayName: _t("Planned Range"),
    supportedTypes: ["datetime", "date"],
    extractProps: ({ options }) => ({
        endField: options?.end_field || "date_deadline",
    }),
};

registry.category("fields").add("pe_planned_range", plannedRangeField);
