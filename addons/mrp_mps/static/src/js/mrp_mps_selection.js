// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, proxy, t, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { SelectMenu } from "@web/core/select_menu/select_menu";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

/** Period selector widget; zero means every period, N is a 1-based period. */
export class MpsSelection extends Component {
    static template = "mrp_mps.MpsSelection";
    static components = { SelectMenu };
    props = useProps({ ...standardFieldProps });

    setup() {
        this.state = proxy({ open: false });
    }

    _parsePeriods() {
        const raw = this.props.record?.data?.period_choices_json;
        if (raw) {
            try {
                const parsed = JSON.parse(raw);
                if (Array.isArray(parsed) && parsed.length) {
                    return parsed;
                }
            } catch (_error) {
                return this.props.record?.data?.periods || [];
            }
        }
        return this.props.record?.data?.periods || [];
    }

    get choices() {
        const result = [{ value: 0, label: "All periods" }];
        for (const row of this._parsePeriods()) {
            const fallback = `Period ${row.date_index + 1}`;
            result.push({
                value: row.date_index + 1,
                label: row.period_label || fallback,
            });
        }
        return result;
    }

    get value() {
        return this.props.record?.data?.[this.props.name] ?? 1;
    }

    onSelect(value) {
        if (this.props.readonly) {
            return;
        }
        this.props.record.update({ [this.props.name]: value });
    }
}

export const mpsSelectionField = {
    component: MpsSelection,
    supportedTypes: ["integer", "selection"],
};

registry.category("fields").add("mps_selection", mpsSelectionField);