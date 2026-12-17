// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, proxy, t, useProps } from "@odoo/owl";  // mps-clean
import { registry } from "@web/core/registry";  // mps-clean
import { SelectMenu } from "@web/core/select_menu/select_menu";  // mps-clean
import { standardFieldProps } from "@web/views/fields/standard_field_props";  // mps-clean

/** Period selector widget; zero means every period, N is a 1-based period. */
export class MpsSelection extends Component {  // mps-clean
    static template = "mrp_mps.MpsSelection";  // mps-clean
    static components = { SelectMenu };  // mps-clean
    props = useProps({ ...standardFieldProps });  // mps-clean

    setup() {
        this.state = proxy({ open: false });  // mps-clean
    }

    _parsePeriods() {
        const raw = this.props.record?.data?.period_choices_json;  // mps-clean
        if (raw) {
            try {
                const parsed = JSON.parse(raw);  // mps-clean
                if (Array.isArray(parsed) && parsed.length) {  // mps-clean
                    return parsed;
                }
            } catch (_error) {
                return this.props.record?.data?.periods || [];  // mps-clean
            }
        }
        return this.props.record?.data?.periods || [];  // mps-clean
    }

    get choices() {
        const result = [{ value: 0, label: "All periods" }];  // mps-clean
        for (const row of this._parsePeriods()) {  // mps-clean
            const fallback = `Period ${row.date_index + 1}`;
            result.push({
                value: row.date_index + 1,  // mps-clean
                label: row.period_label || fallback,  // mps-clean
            });
        }
        return result;
    }

    get value() {
        return this.props.record?.data?.[this.props.name] ?? 1;  // mps-clean
    }

    onSelect(value) {
        if (this.props.readonly) {  // mps-clean
            return;
        }
        this.props.record.update({ [this.props.name]: value });  // mps-clean
    }
}

export const mpsSelectionField = {  // mps-clean
    component: MpsSelection,
    supportedTypes: ["integer", "selection"],  // mps-clean
};

registry.category("fields").add("mps_selection", mpsSelectionField);  // mps-clean
