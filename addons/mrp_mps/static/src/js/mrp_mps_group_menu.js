// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, proxy, t, useProps } from "@odoo/owl";  // mps-clean
import { CheckBox } from "@web/core/checkbox/checkbox";  // mps-clean

export const ROW_ITEMS = [  // mps-clean
    { key: "starting_inventory", label: "Starting Inventory" },  // mps-clean
    { key: "demand_forecast", label: "Demand Forecast" },  // mps-clean
    { key: "actual_demand", label: "Actual Demand" },  // mps-clean
    { key: "actual_demand_year_minus_1", label: "Actual Demand Y-1" },  // mps-clean
    { key: "actual_demand_year_minus_2", label: "Actual Demand Y-2" },  // mps-clean
    { key: "indirect_demand", label: "Indirect Demand Forecast" },  // mps-clean
    { key: "indirect_actual_demand", label: "Indirect Actual Demand" },  // mps-clean
    { key: "to_replenish", label: "To Replenish" },  // mps-clean
    { key: "actual_replenishment", label: "Actual Replenishment" },  // mps-clean
    { key: "safety_stock", label: "Forecasted Stock" },  // mps-clean
    { key: "available_to_promise", label: "Available to Promise" },  // mps-clean
];

/** Company row visibility checkboxes rendered beside the search bar. */
export class MrpMpsGroupMenu extends Component {  // mps-clean
    static template = "mrp_mps.GroupMenu";  // mps-clean
    static components = { CheckBox };  // mps-clean
    props = useProps({
        groups: t.object().optional({}),  // mps-clean
        onToggle: t.function().optional(() => () => {}),  // mps-clean
    });

    setup() {
        this.items = ROW_ITEMS;
        this.state = proxy({});
    }

    isChecked(key) {
        if (key in this.state) {
            return Boolean(this.state[key]);  // mps-clean
        }
        return Boolean(this.props.groups?.[key]);  // mps-clean
    }

    onToggleItem(key, checked) {  // mps-clean
        this.state[key] = checked;  // mps-clean
        this.props.onToggle(key, checked);  // mps-clean
    }
}
