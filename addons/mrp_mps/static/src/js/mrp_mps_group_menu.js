// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, proxy, t, useProps } from "@odoo/owl";
import { CheckBox } from "@web/core/checkbox/checkbox";

export const ROW_ITEMS = [
    { key: "starting_inventory", label: "Starting Inventory" },
    { key: "demand_forecast", label: "Demand Forecast" },
    { key: "actual_demand", label: "Actual Demand" },
    { key: "actual_demand_year_minus_1", label: "Actual Demand Y-1" },
    { key: "actual_demand_year_minus_2", label: "Actual Demand Y-2" },
    { key: "indirect_demand", label: "Indirect Demand Forecast" },
    { key: "indirect_actual_demand", label: "Indirect Actual Demand" },
    { key: "to_replenish", label: "To Replenish" },
    { key: "actual_replenishment", label: "Actual Replenishment" },
    { key: "safety_stock", label: "Forecasted Stock" },
    { key: "available_to_promise", label: "Available to Promise" },
];

/**
 * Persisted company-level row visibility checkboxes shown beside the search bar.
 */
export class MrpMpsGroupMenu extends Component {
    static template = "mrp_mps.GroupMenu";
    static components = { CheckBox };
    props = useProps({
        groups: t.object().optional({}),
        onToggle: t.function().optional(() => () => {}),
    });

    setup() {
        this.items = ROW_ITEMS;
        this.state = proxy({});
    }

    isChecked(key) {
        if (key in this.state) {
            return Boolean(this.state[key]);
        }
        return Boolean(this.props.groups?.[key]);
    }

    onToggleItem(key, checked) {
        this.state[key] = checked;
        this.props.onToggle(key, checked);
    }
}

